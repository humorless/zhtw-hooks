"""Character tables derived from OpenCC (see scripts/gen_tables.py)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


@lru_cache(maxsize=None)
def simplified() -> dict[str, list[str]]:
    """Simplified-only character -> Taiwan-form candidates, in OpenCC order."""
    return json.loads((DATA / "simplified.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def traditional_only() -> frozenset[str]:
    """Characters that only exist in Traditional Chinese (Taiwan form)."""
    text = (DATA / "traditional_only.txt").read_text(encoding="utf-8")
    return frozenset(text.split())
