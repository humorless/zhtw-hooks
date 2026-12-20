"""Find Simplified-only characters in text that is meant to be Traditional."""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import tables

# A URL ends at whitespace or CJK/full-width punctuation; a trailing ASCII
# sentence mark is left as text. Non-ASCII letters (IRI paths) stay in the URL.
_INLINE = re.compile(
    r"`[^`\n]+`|https?://[^\s\u3000-\u303f\uff00-\uffef]+?(?=[.,;:)!?]*(?:[\s\u3000-\u303f\uff00-\uffef]|$))"
)
_FENCES = ("```", "~~~")


@dataclass(frozen=True)
class Finding:
    line: int  # 1-based
    char: str
    suggestions: tuple[str, ...]


def _blank(match: re.Match[str]) -> str:
    return " " * len(match.group(0))


def mask(text: str) -> str:
    """Blank out code blocks, inline code and URLs, keeping length and newlines."""
    out = []
    fence: str | None = None
    for line in text.split("\n"):
        marker = line.lstrip()[:3]
        if fence is None:
            if marker in _FENCES:
                fence = marker
                out.append(" " * len(line))
            else:
                out.append(_INLINE.sub(_blank, line))
        else:
            if marker == fence:
                fence = None
            out.append(" " * len(line))
    return "\n".join(out)


def is_traditional_doc(text: str) -> bool:
    """True when the masked text has at least one Traditional-only character."""
    only = tables.traditional_only()
    return any(ch in only for ch in mask(text))


def find_simplified(text: str, lines: set[int] | None = None) -> list[Finding]:
    """Simplified-only characters per line, once per character per line."""
    table = tables.simplified()
    found: list[Finding] = []
    for number, line in enumerate(mask(text).split("\n"), start=1):
        if lines is not None and number not in lines:
            continue
        seen: set[str] = set()
        for ch in line:
            if ch in table and ch not in seen:
                seen.add(ch)
                found.append(Finding(number, ch, tuple(table[ch])))
    return found
