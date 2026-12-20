from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from zhtw_hooks import check, log

NOW = datetime(2026, 12, 20, 6, 0, 0, tzinfo=timezone.utc)

MESSAGE_FIXTURE = (
    "zhtw-hooks：剛寫入的 {path} 有簡體字，這份檔案其他部分是繁體中文：\n"
    "- 第 2 行：数 → 數\n"
    "已記錄到 {log_path}。可以現在修正，也可以之後執行 report 指令"
    "（Claude Code：/zhtw-hooks:report；pi：/zhtw-report）"
    "一次列出所有還沒改的地方。如果是刻意引用的簡體原文，可以忽略。"
)


class CheckTest(unittest.TestCase):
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

    def make(self, name: str, content: str | bytes) -> str:
        p = os.path.join(self.d, name)
        data = content.encode("utf-8") if isinstance(content, str) else content
        Path(p).write_bytes(data)
        return p

    def run_check(self, p: str, before="這是文件。\n", **kw):
        return check.check_write(
            p, before, agent="claude-code", session="s1", cwd=self.d, now=NOW, **kw
        )

    def test_reports_and_logs(self):
        p = self.make("a.md", "這是文件。\n這裡有数。\n")
        msg = self.run_check(p)
        self.assertIn("第 2 行：数 → 數", msg)
        [e] = log.read()
        self.assertEqual(
            (e["agent"], e["line"], e["char"], e["suggestions"]),
            ("claude-code", 2, "数", ["數"]),
        )
        self.assertEqual(e["ts"], "2026-12-20T06:00:00Z")
        self.assertEqual((e["session"], e["cwd"], e["path"]), ("s1", self.d, p))

    def test_logs_resolved_path_through_symlink(self):
        real = os.path.join(self.d, "real")
        os.makedirs(real)
        link = os.path.join(self.d, "link")
        os.symlink(real, link)
        Path(real, "a.md").write_text("這是文件。\n這裡有数。\n", encoding="utf-8")
        msg = self.run_check(os.path.join(link, "a.md"))
        resolved = os.path.join(real, "a.md")
        self.assertIn(resolved, msg)
        [e] = log.read()
        self.assertEqual(e["path"], resolved)

    def test_pure_simplified_file_skipped(self):
        p = self.make("a.md", "这是简体文件\n")
        self.assertIsNone(self.run_check(p))
        self.assertEqual(log.read(), [])

    def test_old_problem_not_reported(self):
        p = self.make("a.md", "這是数文件。\n新增一行。\n")
        self.assertIsNone(self.run_check(p, before="這是数文件。\n"))
        self.assertEqual(log.read(), [])

    def test_new_file_checks_all_lines(self):
        p = self.make("a.md", "這是文件。\n這裡有数。\n")
        self.assertIn("第 2 行", self.run_check(p, before=None))

    def test_snippets_limit_lines(self):
        p = self.make("a.md", "這是数文件。\n這裡有发。\n")
        msg = self.run_check(p, before=None, snippets=["這裡有发。"])
        self.assertIn("第 2 行：发 → 發／髮", msg)
        self.assertNotIn("第 1 行", msg)

    def test_skips_lockfile_binary_large_nonutf8_missing(self):
        text = "這是文件。這裡有数。\n"
        paths = [
            self.make("yarn.lock", text),
            self.make("b.md", text.encode("utf-8") + b"\0"),
            self.make("big.md", text + "a" * check.MAX_BYTES),
            self.make("bad.md", text.encode("utf-8") + b"\xff\xfe"),
            os.path.join(self.d, "missing.md"),
        ]
        for p in paths:
            self.assertIsNone(self.run_check(p, before=None), p)
        self.assertEqual(log.read(), [])

    def test_message_copy(self):
        p = self.make("a.md", "這是文件。\n這裡有数。\n")
        msg = self.run_check(p)
        self.assertEqual(msg, MESSAGE_FIXTURE.format(path=p, log_path=log.log_path()))

    @unittest.skipIf(os.name == "nt" or os.geteuid() == 0, "needs POSIX permissions")
    def test_unwritable_log_still_returns_message(self):
        locked = os.path.join(self.d, "locked")
        os.makedirs(locked)
        log_file = os.path.join(locked, "state", "log.jsonl")
        os.environ["ZHTW_HOOKS_LOG"] = log_file
        p = self.make("a.md", "這是文件。\n這裡有数。\n")
        os.chmod(locked, 0o500)
        try:
            msg = self.run_check(p)
        finally:
            os.chmod(locked, 0o700)
        expected = MESSAGE_FIXTURE.format(path=p, log_path=log_file).replace(
            f"已記錄到 {log_file}。", f"無法寫入 log（{log_file}），這次沒有記錄。"
        )
        self.assertEqual(msg, expected)
        self.assertFalse(os.path.exists(log_file))

    def test_truncates_listing_but_logs_all(self):
        body = "".join("這是文件，有数。\n" for _ in range(25))
        p = self.make("a.md", body)
        msg = self.run_check(p, before=None)
        self.assertEqual(msg.count("→"), check.MAX_LISTED)
        self.assertIn("……另有 5 處，見 log", msg)
        self.assertEqual(len(log.read()), 25)


if __name__ == "__main__":
    unittest.main()
