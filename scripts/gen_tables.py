"""Generate data/simplified.json and data/traditional_only.txt from OpenCC tables."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OPENCC = ROOT / "data" / "opencc"
DATA = ROOT / "data"


def read_table(name: str) -> dict[str, list[str]]:
    table: dict[str, list[str]] = {}
    for line in (OPENCC / name).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        key, _, rest = line.partition("\t")
        table[key] = rest.split()
    return table


def build() -> tuple[dict[str, list[str]], list[str]]:
    st = read_table("STCharacters.txt")
    ts = read_table("TSCharacters.txt")
    tw = read_table("TWVariants.txt")

    def to_tw(ch: str) -> str:
        return tw[ch][0] if ch in tw else ch

    traditional: set[str] = {to_tw(k) for k in ts}
    traditional.update(to_tw(v) for values in tw.values() for v in values)

    simplified: dict[str, list[str]] = {}
    for s, values in st.items():
        cands = list(dict.fromkeys(to_tw(v) for v in values))
        if s in cands or s in traditional:
            continue
        simplified[s] = cands

    trad_only = {to_tw(k) for k, values in ts.items() if k not in values}
    trad_only -= set(st)
    return simplified, sorted(trad_only)


def main() -> None:
    simplified, trad_only = build()
    lines = [
        json.dumps(ch, ensure_ascii=False)
        + ": "
        + json.dumps(simplified[ch], ensure_ascii=False)
        for ch in sorted(simplified)
    ]
    (DATA / "simplified.json").write_text(
        "{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8"
    )
    (DATA / "traditional_only.txt").write_text(
        "\n".join(trad_only) + "\n", encoding="utf-8"
    )
    print(f"simplified: {len(simplified)}")
    print(f"traditional_only: {len(trad_only)}")


if __name__ == "__main__":
    main()
