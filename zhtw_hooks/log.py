"""Shared 30-day JSONL log of reported findings."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

RETENTION = timedelta(days=30)
_TS_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def _is_windows() -> bool:
    return os.name == "nt"


def log_path() -> Path:
    override = os.environ.get("ZHTW_HOOKS_LOG")
    if override:
        return Path(override)
    if _is_windows():
        base = os.environ.get("LOCALAPPDATA")
        if base:
            return Path(base) / "zhtw-hooks" / "log.jsonl"
    xdg = os.environ.get("XDG_STATE_HOME")
    if xdg:
        return Path(xdg) / "zhtw-hooks" / "log.jsonl"
    return Path.home() / ".local" / "state" / "zhtw-hooks" / "log.jsonl"


def _parse_lines(text: str) -> list[dict]:
    entries = []
    for line in text.splitlines():
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            entries.append(value)
    return entries


def read() -> list[dict]:
    try:
        text = log_path().read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return _parse_lines(text)


def _is_old(entry: dict, cutoff: str) -> bool:
    ts = entry.get("ts")
    return isinstance(ts, str) and ts < cutoff


def append(entries: list[dict], now: datetime) -> None:
    path = log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(payload)
    try:
        _prune(path, (now - RETENTION).strftime(_TS_FORMAT))
    except OSError:
        pass  # entries are written; pruning is retried on the next append


def _prune(path: Path, cutoff: str) -> None:
    kept = read()
    if not kept or not _is_old(kept[0], cutoff):
        return
    kept = [e for e in kept if not _is_old(e, cutoff)]
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".log-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            for e in kept:
                fh.write(json.dumps(e, ensure_ascii=False) + "\n")
        os.replace(tmp, path)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
