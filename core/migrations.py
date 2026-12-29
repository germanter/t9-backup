"""
Schema migrations for every JSON document T9 writes.

Each document kind has a chain of step functions: STEPS[kind][n] turns a
version-n document into version n+1. `upgrade` walks the chain up to the
version in central.config.SCHEMA. Documents from a NEWER app are refused
rather than silently mangled.
"""
from __future__ import annotations

from typing import Callable

from central.config import SCHEMA

Step = Callable[[dict], dict]

# kind -> {from_version: step}
def _item_1_to_2(doc: dict) -> dict:
    doc.setdefault("encrypted", True)          # everything before v2 was private
    return doc


STEPS: dict[str, dict[int, Step]] = {
    "settings": {},
    "item": {1: _item_1_to_2},
    "creds": {},
    "vault": {},
    "manifest": {},
    "tool": {},
    "draft": {},
}


class SchemaError(RuntimeError):
    pass


def upgrade(kind: str, doc: dict) -> tuple[dict, bool]:
    """Returns (document, changed)."""
    target = SCHEMA[kind]
    v = int(doc.get("schema_version", 1))
    if v > target:
        raise SchemaError(
            f"{kind} document is schema v{v}, this T9 understands up to v{target}. "
            "Update T9 to open it."
        )
    changed = False
    while v < target:
        step = STEPS[kind].get(v)
        if step is None:
            raise SchemaError(f"No migration for {kind} v{v} → v{v + 1}.")
        doc = step(dict(doc))
        v += 1
        doc["schema_version"] = v
        changed = True
    doc.setdefault("schema_version", target)
    return doc, changed


def stamp(kind: str, doc: dict) -> dict:
    doc["schema_version"] = SCHEMA[kind]
    return doc
