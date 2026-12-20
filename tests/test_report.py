from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from zhtw_hooks import log, report

NOW = datetime(2026, 12, 20, 6, 0, 0, tzinfo=timezone.utc)
TS = "2026-12-20T06:00:00Z"


class ReportTest(unittest.TestCase):
    def setUp(self):
        self._saved = os.environ.get("ZHTW_HOOKS_LOG")
        self._tmp = tempfile.TemporaryDirectory()
        self.d = os.path.realpath(self._tmp.name)
        os.environ["ZHTW_HOOKS_LOG"] = os.path.join(self.d, "state", "log.jsonl")

    def tearDown(self):
        if self._saved is None:
            os.environ.pop("ZHTW_HOOKS_LOG", None)
        else:
            os.environ["ZHTW_HOOKS_LOG"] = self._saved
        self._tmp.cleanup()

    def make(self, rel: str, content: str) -> str:
        p = os.path.join(self.d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        Path(p).write_text(content, encoding="utf-8")
        return p

    def record(self, path: str, char: str, line: int = 1) -> None:
        log.append(
            [
                {
                    "ts": TS,
                    "agent": "claude-code",
                    "session": "s1",
                    "cwd": self.d,
                    "path": path,
                    "line": line,
                    "char": char,
                    "suggestions": [],
                }
            ],
            NOW,
        )

    def test_lists_only_remaining(self):
        fixed = self.make("proj/fixed.md", "這是文件。\n已經改成數。\n")
        left = self.make("proj/left.md", "這是文件。\n另一行。\n這裡有数。\n")
        self.record(fixed, "数", 2)
        self.record(left, "数", 2)
        out = report.build(os.path.join(self.d, "proj"))
        self.assertEqual(
            out,
            f"zhtw-hooks：1 個檔案還有簡體字\n{left}\n- 第 3 行：数 → 數",
        )

    def test_only_logged_chars_are_kept(self):
        p = self.make("proj/a.md", "這是文件。\n数和发。\n")
        self.record(p, "数")
        out = report.build(os.path.join(self.d, "proj"))
        self.assertIn("数 → 數", out)
        self.assertNotIn("发", out)

    def test_multiple_files_and_suggestions(self):
        a = self.make("proj/a.md", "這是文件。\n发。\n")
        b = self.make("proj/b.md", "這是文件。\n数。\n")
        self.record(a, "发")
        self.record(b, "数")
        self.record(a, "发", 2)
        out = report.build(self.d)
        self.assertEqual(
            out,
            f"zhtw-hooks：2 個檔案還有簡體字\n{a}\n- 第 2 行：发 → 發／髮\n{b}\n- 第 2 行：数 → 數",
        )

    def test_deleted_file_not_listed(self):
        p = self.make("proj/gone.md", "這是文件。\n数。\n")
        self.record(p, "数")
        os.remove(p)
        self.assertEqual(report.build(self.d), "zhtw-hooks：沒有還沒改的簡體字。")

    def test_scoped_to_cwd_unless_all(self):
        inside = self.make("proj/in.md", "這是文件。\n数。\n")
        outside = self.make("other/out.md", "這是文件。\n数。\n")
        sibling = self.make("projx/sib.md", "這是文件。\n数。\n")
        for p in (inside, outside, sibling):
            self.record(p, "数")
        proj = os.path.join(self.d, "proj")
        scoped = report.build(proj)
        self.assertIn("1 個檔案", scoped)
        self.assertIn(inside, scoped)
        self.assertNotIn(outside, scoped)
        self.assertNotIn(sibling, scoped)
        self.assertIn("3 個檔案", report.build(proj, all_projects=True))

    def test_symlinked_cwd_matches_resolved_paths(self):
        p = self.make("proj/a.md", "這是文件。\n数。\n")
        self.record(p, "数")
        link = os.path.join(self.d, "link")
        os.symlink(os.path.join(self.d, "proj"), link)
        self.assertIn(p, report.build(link))

    def test_logged_symlink_path_matches_resolved_cwd(self):
        self.make("proj/a.md", "這是文件。\n数。\n")
        link = os.path.join(self.d, "link")
        os.symlink(os.path.join(self.d, "proj"), link)
        self.record(os.path.join(link, "a.md"), "数")
        self.assertIn("1 個檔案", report.build(os.path.join(self.d, "proj")))

    def test_non_utf8_file_skipped(self):
        p = os.path.join(self.d, "bin.md")
        Path(p).write_bytes(b"\xff\xfe\x00bad")
        self.record(p, "数")
        self.assertEqual(report.build(self.d), "zhtw-hooks：沒有還沒改的簡體字。")

    def test_empty(self):
        self.assertEqual(report.build(self.d), "zhtw-hooks：沒有還沒改的簡體字。")


if __name__ == "__main__":
    unittest.main()
