"""List Simplified characters that were logged and are still in the files."""

from __future__ import annotations

import os

from . import log
from .check import format_row, read_text
from .scan import find_simplified

EMPTY = "zhtw-hooks：沒有還沒改的簡體字。"


def _is_under(path: str, root: str) -> bool:
    try:
        return os.path.commonpath([path, root]) == root
    except ValueError:
        return False


def _logged_chars(cwd: str, all_projects: bool) -> dict[str, set[str]]:
    root = os.path.realpath(cwd)
    chars: dict[str, set[str]] = {}
    for entry in log.read():
        path, char = entry.get("path"), entry.get("char")
        if not isinstance(path, str) or not isinstance(char, str):
            continue
        if all_projects or _is_under(os.path.realpath(path), root):
            chars.setdefault(path, set()).add(char)
    return chars


def build(cwd: str, all_projects: bool = False) -> str:
    blocks: list[str] = []
    for path, chars in _logged_chars(cwd, all_projects).items():
        text = read_text(path)
        if text is None:
            continue
        rows = [format_row(f) for f in find_simplified(text) if f.char in chars]
        if rows:
            blocks.append("\n".join([path, *rows]))
    if not blocks:
        return EMPTY
    return f"zhtw-hooks：{len(blocks)} 個檔案還有簡體字\n" + "\n".join(blocks)
