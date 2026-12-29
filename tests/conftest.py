import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from central import config  # noqa: E402


@pytest.fixture(autouse=True)
def fast_kdf(monkeypatch):
    monkeypatch.setitem(config.CRYPTO, "kdf", {"time_cost": 1, "memory_kib": 8 * 1024, "parallelism": 1})
    monkeypatch.setitem(config.CRYPTO, "chunk_size", 64 * 1024)


@pytest.fixture
def ctx(tmp_path):
    from core.bootstrap import boot
    return boot(tmp_path / "base")
