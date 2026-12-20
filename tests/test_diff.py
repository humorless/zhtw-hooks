from __future__ import annotations

import time
import unittest

from zhtw_hooks import diff


class DiffTest(unittest.TestCase):
    def test_new_file_all_lines(self):
        self.assertEqual(diff.changed_lines(None, "a\nb\n"), {1, 2})

    def test_overwrite_reports_only_changed(self):
        before = "舊的数字\n第二行\n"
        after = "舊的数字\n第二行改了这\n"
        self.assertEqual(diff.changed_lines(before, after), {2})

    def test_changed_lines_multiple_hunks(self):
        before = "a\nb\nc\nd\n"
        after = "A\nb\nc\nD\n"
        self.assertEqual(diff.changed_lines(before, after), {1, 4})

    def test_changed_lines_crlf(self):
        self.assertEqual(diff.changed_lines("a\r\nb", "a\r\nB"), {2})

    def test_large_markdown_one_line_edit_is_fast(self):
        paras = [f"第 {i} 段文字。" for i in range(15_000)]
        before = "\n\n".join(paras) + "\n"
        edited = list(paras)
        edited[7_000] = "第 7000 段文字，改了。"
        after = "\n\n".join(edited) + "\n"
        start = time.monotonic()
        result = diff.changed_lines(before, after)
        elapsed = time.monotonic() - start
        self.assertEqual(result, {7_000 * 2 + 1})
        self.assertLess(elapsed, 2.0)

    def test_insert_inside_repeated_lines(self):
        self.assertEqual(diff.changed_lines("a\n\n\nb\n", "a\n\n\n\nb\n"), {4})

    def test_fallback_snippet_lines(self):
        after = "一\n二这\n三\n二这\n"
        self.assertEqual(diff.snippet_lines(after, ["二这"]), {2, 4})

    def test_trailing_newline_snippet_covers_only_its_line(self):
        after = "一\n二这\n三\n"
        self.assertEqual(diff.snippet_lines(after, ["二这\n"]), {2})

    def test_line_separator_char_does_not_shift_lines(self):
        sep = chr(0x2028)
        before = "a" + sep + "b\nc\n"
        after = "a" + sep + "b\nC\n"
        self.assertEqual(diff.changed_lines(before, after), {2})

    def test_pure_deletion_reports_nothing(self):
        self.assertEqual(diff.changed_lines("a\nb\nc\n", "a\nc\n"), set())

    def test_empty_before_reports_all_lines(self):
        self.assertEqual(diff.changed_lines("", "a\nb\n"), {1, 2})

    def test_snippet_not_found_is_ignored(self):
        self.assertEqual(diff.snippet_lines("一\n二\n", ["没有"]), set())

    def test_multiline_snippet_covers_all_its_lines(self):
        after = "一\n二这\n三这\n四\n"
        self.assertEqual(diff.snippet_lines(after, ["二这\n三这"]), {2, 3})

    def test_empty_snippet_is_ignored(self):
        self.assertEqual(diff.snippet_lines("一\n", [""]), set())
