"""
PostgreSQL backup engine. Works with any server pg_dump can reach:
Supabase, Neon, RDS, self-hosted … (presets only pre-fill and advise).
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import threading
from pathlib import Path

from core.feature import Feature, Field, TestResult, ToolMissing, load_presets
from core.tools import NO_WINDOW
from features.postgres import exports
from features.postgres.tool import SPEC

SSL_MODES = (("require", "require"), ("verify-full", "verify-full"), ("prefer", "prefer"), ("disable", "disable"))


def _env(cfg: dict, secrets: dict) -> dict:
    env = os.environ.copy()
    env.update({
        "PGPASSWORD": secrets.get("password", ""),
        "PGSSLMODE": cfg.get("sslmode") or "prefer",
        "PGCONNECT_TIMEOUT": "20",
        "PGAPPNAME": "T9 Backup",
    })
    return env


def _schemas(cfg: dict) -> list[str]:
    return [s.strip() for s in (cfg.get("schemas") or "").replace("\n", ",").split(",") if s.strip()]


def _connect(cfg: dict, secrets: dict):
    """
    pg8000 (pure Python, so it runs on every OS and CPU T9 ships for).
    sslmode follows libpq: disable · prefer (TLS, else plain) · require (TLS, no cert check)
    · verify-full (TLS + certificate + host name).
    """
    import pg8000.native

    from core.tls import context
    mode = cfg.get("sslmode") or "prefer"

    def connect(ssl_ctx):
        return pg8000.native.Connection(
            user=cfg["user"], password=secrets.get("password", ""), host=cfg["host"],
            port=int(cfg.get("port") or 5432), database=cfg.get("database") or "postgres",
            ssl_context=ssl_ctx, timeout=20, application_name="T9 Backup")

    if mode == "disable":
        return connect(None)
    if mode == "verify-full":
        return connect(context(verify=True))
    if mode == "prefer":
        try:
            return connect(context(verify=False))
        except Exception:
            return connect(None)
    return connect(context(verify=False))          # require


def server_version(cfg: dict, secrets: dict) -> tuple[int, str]:
    conn = _connect(cfg, secrets)
    try:
        num = int(conn.run("show server_version_num")[0][0])
        text = conn.run("show server_version")[0][0]
    finally:
        conn.close()
    return num // 10000, text


class PostgresFeature(Feature):
    id = "postgres"
    name = "PostgreSQL"
    category = "database"
    icon = "database"
    description = "Full logical backup with pg_dump (custom format: compressed, selectively restorable)."
    tools = ("pg",)
    fields = (
        Field("host", "Host", required=True, mono=True),
        Field("port", "Port", "int", default=5432, required=True),
        Field("database", "Database", default="postgres", required=True, mono=True),
        Field("user", "User", required=True, mono=True),
        Field("password", "Password", "secret", required=True),
        Field("sslmode", "SSL mode", "choice", default="require", choices=SSL_MODES),
        Field("schemas", "Schemas", placeholder="empty = everything readable", mono=True,
              help="Comma separated. Leave empty to dump all schemas the user can read."),
        Field("no_owner", "Skip ownership (--no-owner)", "bool", default=True,
              help="Makes the dump restorable into a different project or server."),
    )
    presets = load_presets(Path(__file__).with_name("presets.json"))
    exports = exports.EXPORTS

    def tool_specs(self) -> list:
        return [SPEC]

    def summary(self, config: dict) -> str:
        return f"{config.get('user', '')}@{config.get('host', '')}:{config.get('port', '')}/{config.get('database', '')}"

    def test_connection(self, config: dict, secrets: dict) -> TestResult:
        try:
            major, text = server_version(config, secrets)
        except Exception as e:
            return TestResult(False, str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__)
        return TestResult(True, f"Connected · PostgreSQL {text}", {"server_major": major, "server_version": text})

    def backup(self, ctx) -> dict:
        cfg, sec = ctx.config, ctx.secrets
        ctx.progress(None, "Connecting…")
        major, text = server_version(cfg, sec)
        ctx.log(f"server {text}")
        tool = ctx.tools.pick("pg", major)
        if tool is None:
            raise ToolMissing("pg", major, f"This server runs PostgreSQL {major}. Install PostgreSQL client {major} or newer from Tools.")
        ctx.log(f"pg_dump {tool.version}")
        ctx.check_cancel()

        cmd = [str(tool.exe("pg_dump")), "-h", cfg["host"], "-p", str(cfg.get("port") or 5432),
               "-U", cfg["user"], "-d", cfg.get("database") or "postgres",
               "-Fc", "--no-password"]
        if cfg.get("no_owner", True):
            cmd.append("--no-owner")
        for s in _schemas(cfg):
            cmd += ["--schema", s]

        ctx.progress(None, "Dumping…")
        with tempfile.TemporaryFile() as err, ctx.payload("database.dump", {"format": "pg_dump -Fc"}) as out:
            proc = subprocess.Popen(cmd, env=_env(cfg, sec), stdout=subprocess.PIPE, stderr=err,
                                    creationflags=NO_WINDOW)
            stop = threading.Event()

            def watchdog():
                while not stop.wait(0.3):
                    if ctx.is_cancelled():
                        proc.kill()
                        return
            threading.Thread(target=watchdog, daemon=True).start()
            total = 0
            try:
                while True:
                    block = proc.stdout.read(1 << 20)
                    if not block:
                        break
                    out.write(block)
                    total += len(block)
                    ctx.progress(None, f"Dumping… {total / 1e6:,.1f} MB")
                rc = proc.wait()
            finally:
                stop.set()
                if proc.poll() is None:
                    proc.kill()
                proc.stdout.close()
            err.seek(0)
            stderr = err.read().decode("utf-8", "replace").strip()

        ctx.check_cancel()
        if rc != 0 or total == 0:
            raise RuntimeError(f"pg_dump failed (exit {rc}).\n{stderr}".strip())
        if stderr:
            ctx.log(stderr[-2000:])
        return {
            "server_version": text,
            "server_major": major,
            "pg_dump_version": tool.version,
            "host": cfg.get("host"),
            "database": cfg.get("database"),
            "schemas": _schemas(cfg) or "all",
            "dump_bytes": total,
        }


FEATURE = PostgresFeature()
