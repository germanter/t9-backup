"""
Feature registry. Reads central.config.FEATURES; nothing else in the app
knows which engines exist.
"""
from __future__ import annotations

import importlib
import logging

from central.config import FEATURES
from core.feature import Feature

log = logging.getLogger("t9.registry")


class Registry:
    def __init__(self):
        self._features: dict[str, Feature] = {}
        self.failed: dict[str, str] = {}
        for fid, cfg in FEATURES.items():
            if not cfg.get("enabled"):
                continue
            try:
                mod = importlib.import_module(cfg["module"])
                feat: Feature = mod.FEATURE
                assert feat.id == fid, f"{cfg['module']} declares id {feat.id!r}, config says {fid!r}"
                self._features[fid] = feat
            except Exception as e:                       # a broken engine must not kill the app
                log.exception("feature %s failed to load", fid)
                self.failed[fid] = str(e)

    def enabled(self) -> list[Feature]:
        return list(self._features.values())

    def get(self, fid: str) -> Feature | None:
        return self._features.get(fid)

    def is_enabled(self, fid: str) -> bool:
        return fid in self._features

    def tool_specs(self) -> list:
        seen, out = set(), []
        for f in self._features.values():
            for spec in f.tool_specs():
                if spec.id not in seen:
                    seen.add(spec.id)
                    out.append(spec)
        return out
