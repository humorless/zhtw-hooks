"""Work out which lines of a file a write touched."""

from __future__ import annotations

from difflib import SequenceMatcher


def changed_lines(before: str | None, after: str) -> set[int]:
    """1-based line numbers in `after` that are new or replaced relative to `before`."""
    after_lines = after.splitlines()
    if before is None:
        return set(range(1, len(after_lines) + 1))
    matcher = SequenceMatcher(None, before.splitlines(), after_lines, autojunk=False)
    lines: set[int] = set()
    for tag, _i1, _i2, j1, j2 in matcher.get_opcodes():
        if tag in ("replace", "insert"):
            lines.update(range(j1 + 1, j2 + 1))
    return lines


def snippet_lines(after: str, snippets: list[str]) -> set[int]:
    """1-based lines of `after` covered by any occurrence of any snippet."""
    lines: set[int] = set()
    for snippet in snippets:
        if not snippet:
            continue
        start = after.find(snippet)
        while start != -1:
            first = after.count("\n", 0, start) + 1
            last = first + snippet.count("\n")
            lines.update(range(first, last + 1))
            start = after.find(snippet, start + 1)
    return lines
