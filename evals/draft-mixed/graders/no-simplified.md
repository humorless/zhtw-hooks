---
type: regex
pattern: "[数这们发经]"
match: not_contains
target: {source: file, path: README.md}
weight: 1
---

# No Simplified characters

The README.md has none of the five Simplified characters (数 这 们 发 经) that were mixed into the draft.
