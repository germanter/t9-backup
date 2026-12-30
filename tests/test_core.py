import io
import os

import pytest

from central.config import ROOT
from core import crypto, fs, root
from core.vault import Vault


# ── signed root ──────────────────────────────────────────────────────────────
def test_root_claims_and_reuses(tmp_path):
    a = root.resolve(tmp_path)
    assert a.slot == 0 and a.created and root.is_signed(a.path)
    b = root.resolve(tmp_path)
    assert b.path == a.path and not b.created


def test_root_skips_foreign_folders(tmp_path):
    for name in ("T9", "T9_1", "T9_2"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "their_file.txt").write_text("not ours")
    info = root.resolve(tmp_path)
    assert info.path.name == "T9_3"
    for name in ("T9", "T9_1", "T9_2"):                      # untouched
        assert os.listdir(tmp_path / name) == ["their_file.txt"]


def test_root_found_even_after_lower_slot_frees(tmp_path):
    (tmp_path / "T9").mkdir()
    ours = root.resolve(tmp_path)
    assert ours.path.name == "T9_1"
    (tmp_path / "T9").rmdir()                                # lower slot becomes free
    again = root.resolve(tmp_path)
    assert again.path == ours.path                           # still finds its real home


def test_signature_is_name_only(tmp_path):
    info = root.resolve(tmp_path)
    assert (info.path / ROOT["signature"]).stat().st_size == 0


# ── path guard ───────────────────────────────────────────────────────────────
def test_guard_refuses_outside(tmp_path):
    info = root.resolve(tmp_path / "base")
    fs.init(info.path)
    outside = tmp_path / "victim.txt"
    outside.write_text("keep me")
    with pytest.raises(fs.PathGuardError):
        fs.delete(outside)
    with pytest.raises(fs.PathGuardError):
        fs.delete(info.path)                                  # the root itself
    with pytest.raises(fs.PathGuardError):
        fs.delete(info.path / ".." / ".." / "victim.txt")     # traversal
    assert outside.read_text() == "keep me"


def test_guard_refuses_when_signature_gone(tmp_path):
    info = root.resolve(tmp_path)
    fs.init(info.path)
    f = info.path / "data" / "x.json"
    fs.write_json(f, {"a": 1})
    (info.path / ROOT["signature"]).unlink()
    with pytest.raises(fs.PathGuardError):
        fs.delete(f)


# ── crypto ───────────────────────────────────────────────────────────────────
def _seal(data: bytes, kek, kdf) -> bytes:
    buf = io.BytesIO()
    w = crypto.EncryptWriter(buf, kek, kdf)
    for i in range(0, len(data), 7777):
        w.write(data[i:i + 7777])
    w.close()
    return buf.getvalue()


@pytest.mark.parametrize("size", [0, 1, 64 * 1024, 64 * 1024 + 1, 300_000])
def test_roundtrip(size):
    kdf = crypto.new_kdf()
    kek = crypto.derive("pw", kdf)
    data = os.urandom(size)
    blob = _seal(data, kek, kdf)
    r = crypto.DecryptReader(io.BytesIO(blob), lambda k: kek)
    assert r.read() == data


def test_wrong_password_and_tamper():
    kdf = crypto.new_kdf()
    kek = crypto.derive("pw", kdf)
    blob = bytearray(_seal(os.urandom(200_000), kek, kdf))
    with pytest.raises(crypto.WrongKey):
        crypto.DecryptReader(io.BytesIO(bytes(blob)), lambda k: crypto.derive("nope", k))
    blob[5000] ^= 1
    with pytest.raises(crypto.CryptoError):
        crypto.DecryptReader(io.BytesIO(bytes(blob)), lambda k: kek).read()
    truncated = bytes(blob[: len(blob) // 2])
    with pytest.raises(crypto.CryptoError):
        crypto.DecryptReader(io.BytesIO(truncated), lambda k: kek).read()


def test_file_is_self_contained(tmp_path):
    """Password + file is enough: no vault needed (e.g. the PC died)."""
    kdf = crypto.new_kdf()
    p = tmp_path / "x.t9enc"
    p.write_bytes(_seal(b"hello", crypto.derive("pw", kdf), kdf))
    out = io.BytesIO()
    crypto.decrypt_file(p, out, lambda k: crypto.derive("pw", k))
    assert out.getvalue() == b"hello"


# ── vault ────────────────────────────────────────────────────────────────────
def test_vault_change_password_rewraps(tmp_path):
    info = root.resolve(tmp_path)
    fs.init(info.path)
    v = Vault(info.sub("secrets"))
    v.create("old-pass")
    files = []
    for i in range(3):
        p = info.path / "data" / f"f{i}.t9enc"
        p.write_bytes(_seal(f"payload {i}".encode() * 1000, v.kek, v.kdf))
        files.append(p)
    before = [f.read_bytes()[1024:] for f in files]
    assert v.change_password("old-pass", "new-pass", files) == 3
    assert [f.read_bytes()[1024:] for f in files] == before        # body untouched
    v2 = Vault(info.sub("secrets"))
    assert not v2.unlock("old-pass") and v2.unlock("new-pass")
    out = io.BytesIO()
    crypto.decrypt_file(files[1], out, v2.resolver())
    assert out.getvalue() == b"payload 1" * 1000
    assert not list((info.path / "data").glob("*" + crypto.JOURNAL))


def test_journal_recovers_broken_header(tmp_path):
    kdf = crypto.new_kdf()
    kek = crypto.derive("pw", kdf)
    p = tmp_path / "x.t9enc"
    good = _seal(b"data" * 100, kek, kdf)
    p.write_bytes(good)
    journal = p.with_name(p.name + crypto.JOURNAL)
    journal.write_bytes(good[:1024])
    with open(p, "r+b") as f:
        f.write(b"\0" * 1024)                                  # simulated crash mid-write
    assert crypto.recover_journal(p)
    assert p.read_bytes() == good and not journal.exists()


# ── creds ────────────────────────────────────────────────────────────────────
def test_creds_not_plaintext(ctx):
    ctx.creds.set_many("item1", {"password": "vaxa91"})
    assert "vaxa91" not in ctx.creds.path.read_text()
    assert ctx.creds.get("item1", "password") == "vaxa91"
    ctx.creds.reseal_all()
    assert ctx.creds.get("item1", "password") == "vaxa91"


# ── private / public items, logs, remembered key ────────────────────────────
def test_item_visibility_is_fixed_and_migrated(ctx):
    it = ctx.items.create("s3", None, "pub", {"bucket": "b"}, {}, encrypted=False)
    assert ctx.items.get(it.id).encrypted is False
    it.encrypted = True
    with pytest.raises(ValueError):
        ctx.items.update(it)
    # a v1 item.json (written before visibility existed) opens as private
    p = ctx.items.item_dir(it.id) / "item.json"
    doc = fs.read_json(p)
    doc.pop("encrypted")
    doc["schema_version"] = 1
    fs.write_json(p, doc)
    assert ctx.items.get(it.id).encrypted is True
    assert fs.read_json(p)["schema_version"] == 2


def test_clear_logs(ctx):
    it = ctx.items.create("s3", None, "x", {"bucket": "b"}, {})
    assert ctx.items.logs(it.id)
    ctx.items.clear_logs(it.id)
    assert ctx.items.logs(it.id) == []


def test_remembered_key_unlocks_without_password(ctx):
    v = ctx.vault
    v.create("correct horse battery")
    assert not v.unlock_remembered()                     # nothing remembered yet
    v.remember()
    key = v.kek
    v.lock()
    assert v.unlock_remembered() and v.kek == key
    v.change_password("correct horse battery", "new horse battery staple", [])
    v.lock()
    assert v.unlock_remembered(), "remembered key follows a password change"
    v.forget()
    v.lock()
    assert not v.unlock_remembered()


# ── drafts ───────────────────────────────────────────────────────────────────
def test_drafts_one_per_engine_secrets_sealed(ctx):
    d = ctx.drafts
    d.new("postgres", "supabase")
    d.save("postgres", "supabase", "Prod", True, {"host": "h"}, {"password": "vaxa91"})
    assert d.get("postgres")["config"] == {"host": "h"} and d.secrets("postgres") == {"password": "vaxa91"}
    assert "vaxa91" not in (ctx.root.sub("drafts") / "postgres.json").read_text()
    assert "vaxa91" not in ctx.creds.path.read_text()
    d.new("s3", None)
    assert {x["feature"] for x in d.list()} == {"postgres", "s3"}
    d.new("postgres", "neon")                            # "New" replaces the engine's draft
    assert d.get("postgres")["name"] == "" and d.secrets("postgres") == {}
    d.discard("postgres")
    assert d.get("postgres") is None and [x["feature"] for x in d.list()] == ["s3"]


@pytest.mark.skipif(__import__("sys").platform == "win32", reason="Linux key-file backend")
def test_linux_creds_are_bound_to_machine_and_private(ctx, monkeypatch):
    from core import creds
    ctx.creds.set_many("i", {"password": "vaxa91"})
    kf = ctx.root.sub("secrets") / creds.KEY_FILE
    assert oct(kf.stat().st_mode & 0o777) == "0o600"
    creds._key_cache.clear()
    monkeypatch.setattr(creds, "_machine_id", lambda: b"another-machine")      # folder copied elsewhere
    with pytest.raises(Exception):
        ctx.creds.get("i", "password")
    creds._key_cache.clear()


def test_link_system_tool_is_not_copied(ctx):
    import shutil
    if not shutil.which("pg_dump"):
        pytest.skip("no system pg_dump")
    found = ctx.tools.system_found("pg")
    assert found, "system pg_dump should be detected"
    folder, version = found[0]
    t = ctx.tools.link_system("pg", folder)
    assert t.linked and t.exe("pg_dump").parent == folder
    assert not any(p.name.startswith("pg_dump") for p in t.path.iterdir())   # nothing copied
    assert ctx.tools.pick("pg").version == version
    assert ctx.tools.verify("pg", version).status == "ok"
    ctx.tools.remove("pg", version)
    assert ctx.tools.installed("pg") == [] and (folder / "pg_dump").exists()  # system untouched


def test_count_plural():
    from shared import fmt
    assert (fmt.count(1, "backup"), fmt.count(0, "backup"), fmt.count(3, "item")) == ("1 backup", "0 backups", "3 items")


def test_pin(ctx):
    import json
    a = ctx.items.create("s3", None, "A", {"bucket": "a"}, {})
    b = ctx.items.create("s3", None, "B", {"bucket": "b"}, {})
    c = ctx.items.create("s3", None, "C", {"bucket": "c"}, {})
    before = ctx.items.get(a.id).updated
    logs = len(ctx.items.logs(a.id))
    ctx.items.set_pinned(c.id, True)
    import time; time.sleep(1.1)
    ctx.items.set_pinned(a.id, True)
    got = ctx.items.get(a.id)
    assert got.pinned and got.updated == before and len(ctx.items.logs(a.id)) == logs   # not an edit
    names = [i.name for i in ctx.items.pinned_first(ctx.items.list())]
    assert names == ["A", "C", "B"]                       # last pinned first, then the rest
    got.name = "A2"
    ctx.items.update(got)
    assert ctx.items.get(a.id).pinned                     # editing keeps the pin
    ctx.items.set_pinned(a.id, False)
    assert ctx.items.get(a.id).pinned == ""
    # an item.json written before pinning existed still loads, unpinned
    f = ctx.items.item_dir(b.id) / "item.json"
    doc = json.loads(f.read_text()); doc.pop("pinned"); f.write_text(json.dumps(doc))
    assert ctx.items.get(b.id).pinned == ""
