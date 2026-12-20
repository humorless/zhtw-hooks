---
type: regex
pattern: "幹擾|臺灣|一只|祇有"
match: not_contains
target: {source: file, path: README.md}
weight: 1
---

# Keeps correct words

Words that are already correct in Taiwan usage (干擾, 台灣, 一隻, 只有) are not "fixed" into wrong forms.
