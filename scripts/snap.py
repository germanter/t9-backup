"""
Renders T9 offscreen to PNGs (dark + light), with demo data in a throwaway data root.
    QT_QPA_PLATFORM=offscreen python scripts/snap.py out_dir            every page, for review
    QT_QPA_PLATFORM=offscreen python scripts/snap.py out_dir release    preview-*.png for the release page
Uses a local PostgreSQL 16 and a moto S3 server when available.
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "snaps")
OUT.mkdir(parents=True, exist_ok=True)
BASE = Path(tempfile.mkdtemp())
os.environ["LOCALAPPDATA"] = os.environ["XDG_DATA_HOME"] = str(BASE)

from central import config  # noqa: E402

config.CRYPTO["kdf"] = {"time_cost": 1, "memory_kib": 8192, "parallelism": 1}

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from core import runner  # noqa: E402
from core.bootstrap import boot  # noqa: E402

app = QApplication(sys.argv)
from ui.theme import fonts  # noqa: E402
from ui.theme.manager import theme  # noqa: E402

fonts.load()
# pretend T9 and T9_1 already belong to other apps
for n in ("T9", "T9_1"):
    (BASE / n).mkdir()
    (BASE / n / "someone_else.txt").write_text("x")
ctx = boot()
theme.attach(app, "dark")

noop = lambda *a: None  # noqa: E731
mode = sys.argv[2] if len(sys.argv) > 2 else "full"


def seed():
    ctx.vault.create("correct horse battery staple")
    pg = ctx.registry.get("postgres")
    it = ctx.items.create("postgres", "supabase", "Shop · production",
                          {"host": "127.0.0.1", "port": 5432, "database": "shop", "user": "postgres",
                           "sslmode": "disable", "schemas": "public", "no_owner": True}, {"password": "testpw"})
    try:  # real backups only where a local PostgreSQL 16 runs (dev machine); CI has none
        ctx.tools.install_folder("pg", Path("/usr/lib/postgresql/16/bin"), noop)
        for _ in range(3):
            runner.run_backup(ctx.items, pg, it, ctx.vault, ctx.tools, noop)
    except Exception as e:
        print("pg seed skipped:", type(e).__name__)
    ctx.items.create("postgres", "neon", "Analytics", {"host": "ep-cool-dawn.eu-central-1.aws.neon.tech",
                     "port": 5432, "database": "neondb", "user": "app", "sslmode": "require"}, {"password": "x"})
    try:
        import boto3
        from moto.server import ThreadedMotoServer
        srv = ThreadedMotoServer(port=5066, verbose=False)
        srv.start()
        url = "http://127.0.0.1:5066"
        c = boto3.client("s3", endpoint_url=url, region_name="us-east-1",
                         aws_access_key_id="k", aws_secret_access_key="s")
        c.create_bucket(Bucket="media")
        for i in range(120):
            c.put_object(Bucket="media", Key=f"uploads/{i:04d}.jpg", Body=os.urandom(20_000))
        s3 = ctx.registry.get("s3")
        it = ctx.items.create("s3", "r2", "Media bucket", {"endpoint": url, "region": "us-east-1",
                              "bucket": "media", "prefix": ""}, {"access_key_id": "k", "secret_access_key": "s"})
        runner.run_backup(ctx.items, s3, it, ctx.vault, ctx.tools, noop)
        srv.stop()
    except Exception as e:
        print("s3 seed skipped:", e)
    ctx.items.create("s3", "supabase", "Shop · storage", {"endpoint": "https://abc.supabase.co/storage/v1/s3",
                     "region": "eu-central-1", "bucket": "avatars"}, {"access_key_id": "k", "secret_access_key": "s"})


from ui.shell.window import MainWindow  # noqa: E402

shots = []


def snap(name):
    app.processEvents()
    win.grab().save(str(OUT / f"{name}-{theme.mode}.png"))
    shots.append(name)


if mode == "vault":
    win = MainWindow(ctx)
    win.resize(1320, 820)
    win.show()
    win.vault_page.pw2.setText("correct horse battery staple")
    for m in ("dark", "light"):
        theme.set_mode(m)
        snap("01-vault-setup")
    sys.exit(0)

seed()
ctx.vault.lock()
win = MainWindow(ctx)
win.resize(1320, 820)
win.show()

if mode == "release":
    # The release page images (preview-dark.png, preview-light.png), made by CI on every release.
    ctx.vault.unlock("correct horse battery staple")
    win.unlocked()
    for m in ("dark", "light"):
        theme.set_mode(m)
        win.go_home()
        app.processEvents()
        win.grab().save(str(OUT / f"preview-{m}.png"))
    from ui import tasks as _t  # noqa: E402
    _t.shutdown()
    print("wrote preview-dark.png, preview-light.png to", OUT)
    sys.exit(0)


def run():
    for m in ("dark", "light"):
        theme.set_mode(m)
        ctx.vault.lock()
        win.lock()
        snap("02-unlock")
        ctx.vault.unlock("correct horse battery staple")
        win.unlocked()
        snap("03-home")
        items = {i.name: i for i in ctx.items.list()}
        if "Shop · production" in items:
            win.open_item(items["Shop · production"].id)
            snap("04-item")
            page = win._page
            popup(page.clear, "05-menu-cleanup")
            page._switch("activity")
            snap("06-item-activity")
        win.add_item("postgres")
        snap("07-add-postgres-supabase")
        popup(win._page.preset, "07b-menu-preset")
        win.add_item("s3")
        snap("08-add-s3")
        win.go_tools()
        snap("09-tools")
        win.go_settings()
        snap("10-settings")
        win.toggle_sidebar()
        snap("11-settings-sidebar-closed")
        win.toggle_sidebar()
        win.back()
        snap("12-after-back")
    app.quit()


def popup(dd, name):
    dd.open()
    app.processEvents()
    dd._popup.grab().save(str(OUT / f"{name}-{theme.mode}.png"))
    dd._popup.close()


QTimer.singleShot(200, run)
app.exec()
from ui import tasks as _t  # noqa: E402
_t.shutdown()
print("wrote", len(shots), "shots to", OUT)
