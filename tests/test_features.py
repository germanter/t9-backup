"""End-to-end: real pg_dump against a local server, S3 against moto."""
import csv
import shutil
import subprocess
import threading

import pytest

from core import backups, runner
from core.feature import ToolMissing

PG = {"host": "127.0.0.1", "port": 5432, "database": "shop", "user": "postgres",
      "sslmode": "disable", "schemas": "public", "no_owner": True}
PG_BIN = "/usr/lib/postgresql/16/bin"
noop = lambda *a: None  # noqa: E731

def _pg_up() -> bool:
    import socket
    if shutil.which("pg_dump") is None:
        return False
    try:
        socket.create_connection(("127.0.0.1", 5432), timeout=1).close()
        return True
    except OSError:
        return False


pg_available = pytest.mark.skipif(not _pg_up(), reason="no local postgres server on 127.0.0.1:5432")


@pg_available
def test_postgres_full_cycle(ctx, tmp_path):
    feat = ctx.registry.get("postgres")
    ctx.vault.create("master")
    item = ctx.items.create("postgres", "generic", "Shop DB", PG, {"password": "testpw"})
    assert "testpw" not in (ctx.items.item_dir(item.id) / "item.json").read_text()

    assert feat.test_connection(PG, {"password": "testpw"}).ok
    assert not feat.test_connection(PG, {"password": "wrong"}).ok

    with pytest.raises(ToolMissing):                      # nothing installed yet
        runner.run_backup(ctx.items, feat, item, ctx.vault, ctx.tools, noop)
    assert backups.list_for(ctx.items.backups_dir(item.id), item.id) == []   # no leftovers

    t = ctx.tools.install_folder("pg", PG_BIN, noop)
    assert t.version.startswith("16") and ctx.tools.verify("pg", t.version).status == "ok"

    b = runner.run_backup(ctx.items, feat, item, ctx.vault, ctx.tools, noop)
    assert b.manifest["details"]["pg_dump_version"].startswith("16")
    assert b.payload_files()[0].read_bytes()[:4] == b"T9BK"

    out = tmp_path / "exports"
    raw = runner.run_export(feat, "raw", b, out, ctx.vault.resolver(), ctx.tools, noop)
    assert (raw / "database.dump").read_bytes()[:5] == b"PGDMP"

    csv_dir = runner.run_export(feat, "csv", b, out, ctx.vault.resolver(), ctx.tools, noop)
    rows = list(csv.reader(open(csv_dir / "csv" / "customers.csv", encoding="utf-8")))
    assert len(rows) == 5001 and rows[1][2] == "tab\there\nnewline"
    assert not (csv_dir / "csv" / "private.secret.csv").exists()

    sql = runner.run_export(feat, "sql", b, out, ctx.vault.resolver(), ctx.tools, noop)
    assert "CREATE TABLE public.orders" in (sql / "database.sql").read_text()

    # a real restore into a fresh database proves the dump is complete
    subprocess.run(["su", "postgres", "-c", "dropdb --if-exists shop_restore; createdb shop_restore"], check=True)
    with open(raw / "database.dump", "rb") as dump:
        subprocess.run(["su", "postgres", "-c", "pg_restore -d shop_restore"], stdin=dump)  # "schema public exists" is expected
    n = subprocess.run(["su", "postgres", "-c", "psql -tAd shop_restore -c 'select count(*) from orders'"],
                       capture_output=True, text=True, check=True).stdout.strip()
    assert n == "20000"


@pg_available
def test_postgres_cancel_leaves_nothing(ctx):
    feat = ctx.registry.get("postgres")
    ctx.vault.create("m")
    ctx.tools.install_folder("pg", PG_BIN, noop)
    item = ctx.items.create("postgres", "generic", "x", PG, {"password": "testpw"})
    with pytest.raises(Exception):
        runner.run_backup(ctx.items, feat, item, ctx.vault, ctx.tools, noop, is_cancelled=lambda: True)
    assert list(ctx.items.backups_dir(item.id).iterdir()) == []
    assert ctx.items.logs(item.id)[0]["event"] == "backup_cancelled"


@pytest.fixture
def s3_server():
    from moto.server import ThreadedMotoServer
    server = ThreadedMotoServer(port=5055, verbose=False)
    server.start()
    yield "http://127.0.0.1:5055"
    server.stop()


def test_s3_full_cycle(ctx, tmp_path, s3_server):
    import boto3
    c = boto3.client("s3", endpoint_url=s3_server, region_name="us-east-1",
                     aws_access_key_id="k", aws_secret_access_key="s")
    c.create_bucket(Bucket="media")
    for i in range(30):
        c.put_object(Bucket="media", Key=f"img/{i:03d}.bin", Body=bytes([i]) * (1000 + i * 37))
    c.put_object(Bucket="media", Key="other/readme.txt", Body=b"hi")

    feat = ctx.registry.get("s3")
    ctx.vault.create("master")
    cfg = {"endpoint": s3_server, "region": "us-east-1", "bucket": "media", "prefix": "img/"}
    sec = {"access_key_id": "k", "secret_access_key": "s"}
    assert feat.test_connection(cfg, sec).ok
    item = ctx.items.create("s3", "generic", "Media", cfg, sec)
    b = runner.run_backup(ctx.items, feat, item, ctx.vault, ctx.tools, noop)
    assert b.manifest["details"]["object_count"] == 30

    out = runner.run_export(feat, "extract", b, tmp_path, ctx.vault.resolver(), ctx.tools, noop)
    files = sorted((out / "files" / "img").iterdir())
    assert len(files) == 30 and files[5].read_bytes() == bytes([5]) * (1000 + 5 * 37)
    assert not (out / "files" / "other").exists()


def test_disabled_feature_backups_still_decrypt(ctx, tmp_path, s3_server, monkeypatch):
    import boto3
    c = boto3.client("s3", endpoint_url=s3_server, region_name="us-east-1",
                     aws_access_key_id="k", aws_secret_access_key="s")
    c.create_bucket(Bucket="bkt")
    c.put_object(Bucket="bkt", Key="a.txt", Body=b"A")
    ctx.vault.create("m")
    feat = ctx.registry.get("s3")
    cfg = {"endpoint": s3_server, "region": "us-east-1", "bucket": "bkt"}
    item = ctx.items.create("s3", None, "B", cfg, {"access_key_id": "k", "secret_access_key": "s"})
    b = runner.run_backup(ctx.items, feat, item, ctx.vault, ctx.tools, noop)

    from central import config
    from core.registry import Registry
    monkeypatch.setitem(config.FEATURES, "s3", {**config.FEATURES["s3"], "enabled": False})
    reg = Registry()
    assert reg.get("s3") is None and ctx.items.get(item.id)          # item survives
    out = runner.run_export(None, "raw", b, tmp_path, ctx.vault.resolver(), ctx.tools, noop)
    assert (out / "objects.tar").stat().st_size > 0


def test_public_item_is_stored_unencrypted(ctx, tmp_path, s3_server):
    import boto3
    c = boto3.client("s3", endpoint_url=s3_server, region_name="us-east-1",
                     aws_access_key_id="k", aws_secret_access_key="s")
    c.create_bucket(Bucket="pubb")
    c.put_object(Bucket="pubb", Key="hello.txt", Body=b"hello public")
    ctx.vault.create("m" * 12)
    feat = ctx.registry.get("s3")
    cfg = {"endpoint": s3_server, "region": "us-east-1", "bucket": "pubb"}
    item = ctx.items.create("s3", None, "Pub", cfg, {"access_key_id": "k", "secret_access_key": "s"},
                            encrypted=False)
    b = runner.run_backup(ctx.items, feat, item, ctx.vault, ctx.tools, noop)
    f = b.payload_files()[0]
    assert f.name == "objects.tar" and f.read_bytes()[:4] != b"T9BK" and not b.encrypted
    out = runner.run_export(feat, "extract", b, tmp_path, lambda kdf: None, ctx.tools, noop)   # no key needed
    assert (out / "files" / "hello.txt").read_bytes() == b"hello public"
    from core import backups
    assert f not in backups.all_encrypted_files(ctx.root.sub("items"))
