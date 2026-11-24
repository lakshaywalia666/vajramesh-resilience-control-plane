from __future__ import annotations

from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def dashboard_document() -> str:
    path = Path(__file__).with_name("dashboard.html")
    value = path.read_text(encoding="utf-8")
    if not 1_000 <= len(value.encode("utf-8")) <= 256 * 1024:
        raise ValueError("operator dashboard must contain between 1 KB and 256 KB")
    return value
