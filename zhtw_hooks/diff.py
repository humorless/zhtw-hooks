"""Work out which lines of a file a write touched."""

from __future__ import annotations

from difflib import SequenceMatcher


def _lines(text: str) -> list[str]:
    """Split on newline only, like scan.py, dropping the empty tail after a final newline."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def changed_lines(before: str | None, after: str) -> set[int]:
    """1-based line numbers in `after` that are new or replaced relative to `before`."""
    after_lines = _lines(after)
    if before is None:
        return set(range(1, len(after_lines) + 1))
    before_lines = _lines(before)
    # Strip the common head and tail first: SequenceMatcher is slow on long
    # files with many repeated lines (blank lines in Markdown), and a typical
    # edit touches a small region.
    limit = min(len(before_lines), len(after_lines))
    head = 0
    while head < limit and before_lines[head] == after_lines[head]:
        head += 1
    tail = 0
    while (
        tail < limit - head
        and before_lines[len(before_lines) - 1 - tail]
        == after_lines[len(after_lines) - 1 - tail]
    ):
        tail += 1
    matcher = SequenceMatcher(
        None,
        before_lines[head : len(before_lines) - tail],
        after_lines[head : len(after_lines) - tail],
        autojunk=False,
    )
    lines: set[int] = set()
    for tag, _i1, _i2, j1, j2 in matcher.get_opcodes():
        if tag in ("replace", "insert"):
            lines.update(range(head + j1 + 1, head + j2 + 1))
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
            last = first + snippet.rstrip("\n").count("\n")
            lines.update(range(first, last + 1))
            start = after.find(snippet, start + 1)
    return lines
