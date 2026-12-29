"""
PostgreSQL exports, run on a decrypted backup.

  sql   → plain SQL script (pg_restore -f)
  csv   → one CSV per table of chosen schemas, parsed from COPY blocks
The engine-independent "raw" export (the .dump file itself) lives in core.runner.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

from core.feature import Export, ExportContext, ToolMissing
from core.tools import run_quiet, vkey

CSV_SCHEMAS = ("public",)

_COPY = re.compile(
    r'^COPY\s+(?:"?(?P<schema>[^".\s]+)"?\.)?"?(?P<table>[^".\s(]+)"?\s*\((?P<cols>.*?)\)\s+FROM\s+stdin;',
    re.IGNORECASE,
)
_UNESCAPE = {"t": "\t", "n": "\n", "r": "\r", "\\": "\\", "b": "\b", "f": "\f", "v": "\v"}


def _restore_tool(ctx: ExportContext):
    need = vkey(ctx.manifest.get("details", {}).get("pg_dump_version", "0"))[:1] or (0,)
    tool = ctx.tools.pick("pg", need[0] or None)
    if tool is None:
        raise ToolMissing("pg", need[0], f"Install PostgreSQL client {need[0]} or newer from Tools to read this dump.")
    return tool


def _pg_restore(ctx: ExportContext, out_sql: Path, extra: list[str]) -> None:
    tool = _restore_tool(ctx)
    dump = ctx.plain_files["database.dump"]
    r = run_quiet([str(tool.exe("pg_restore")), *extra, "-f", str(out_sql), str(dump)])
    if r.returncode != 0 and not out_sql.exists():
        raise RuntimeError(f"pg_restore failed:\n{r.stderr.strip()}")


def _unescape(field: str) -> str:
    if field == r"\N":
        return ""
    return re.sub(r"\\(.)", lambda m: _UNESCAPE.get(m.group(1), m.group(1)), field)


def export_sql(ctx: ExportContext) -> Path:
    ctx.progress(None, "Generating SQL…")
    out = ctx.out_dir / "database.sql"
    _pg_restore(ctx, out, [])
    return ctx.out_dir


def export_csv(ctx: ExportContext) -> Path:
    ctx.progress(None, "Extracting table data…")
    tmp_sql = ctx.out_dir / "_data.sql"
    args = ["--data-only"]
    for s in CSV_SCHEMAS:
        args += ["--schema", s]
    _pg_restore(ctx, tmp_sql, args)

    csv_dir = ctx.out_dir / "csv"
    csv_dir.mkdir(parents=True, exist_ok=True)
    stats: dict[str, int] = {}
    writer = handle = None
    current = ""
    with open(tmp_sql, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if writer is None:
                m = _COPY.match(line)
                if not m:
                    continue
                schema = (m.group("schema") or "public").lower()
                current = f"{schema}.{m.group('table')}" if schema not in CSV_SCHEMAS[:1] else m.group("table")
                cols = [c.strip().strip('"') for c in m.group("cols").split(",")]
                handle = open(csv_dir / f"{current}.csv", "w", newline="", encoding="utf-8")
                writer = csv.writer(handle)
                writer.writerow(cols)
                stats[current] = 0
            elif line.rstrip("\r\n") == r"\.":
                handle.close()
                writer = handle = None
                ctx.progress(None, f"{len(stats)} tables…")
            else:
                writer.writerow([_unescape(x) for x in line.rstrip("\r\n").split("\t")])
                stats[current] += 1
    if handle:
        handle.close()
    tmp_sql.unlink(missing_ok=True)
    (ctx.out_dir / "tables.txt").write_text(
        "\n".join(f"{t:<48} {n:>12,}" for t, n in sorted(stats.items())) + "\n", encoding="utf-8")
    return ctx.out_dir


EXPORTS = (
    Export("sql", "SQL script", "file-code", export_sql, ("pg",)),
    Export("csv", "Tables → CSV (public)", "table", export_csv, ("pg",)),
)
