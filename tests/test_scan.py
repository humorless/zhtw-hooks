from __future__ import annotations

import unittest

from zhtw_hooks import scan


class ScanTest(unittest.TestCase):
    def test_reports_single_char_in_traditional_sentence(self):
        f = scan.find_simplified("這是測試。\n資料庫裡的数據很多。\n")
        self.assertEqual(f, [scan.Finding(2, "数", ("數",))])

    def test_reports_ambiguous_with_all_candidates(self):
        f = scan.find_simplified("頭发")
        self.assertEqual(f[0].suggestions, ("發", "髮"))

    def test_no_false_positives(self):
        text = "干擾、皇后、公里、台灣、一隻、只有。✅ ✓ é 堃 喆"
        self.assertEqual(scan.find_simplified(text), [])

    def test_fenced_block_ignored(self):
        text = "說明：\n```\n这是简体范例\n```\n"
        self.assertEqual(scan.find_simplified(text), [])

    def test_unclosed_fence_ignored_to_end(self):
        self.assertEqual(scan.find_simplified("說明\n```\n这个\n"), [])

    def test_inline_code_and_url_ignored(self):
        text = "請看 `这个` 與 https://example.com/这个 。"
        self.assertEqual(scan.find_simplified(text), [])

    def test_url_stops_at_fullwidth_punctuation(self):
        text = "請見 https://example.com，这里有说明。"
        chars = [x.char for x in scan.find_simplified(text)]
        self.assertIn("这", chars)
        self.assertIn("说", chars)

    def test_url_trailing_ascii_punctuation_is_text(self):
        masked = scan.mask("見 https://example.com/a). 這")
        self.assertEqual(masked, "見 " + " " * len("https://example.com/a") + "). 這")

    def test_url_with_long_dot_run_is_linear(self):
        import time

        start = time.perf_counter()
        found = scan.find_simplified("https://a" + "." * 20000 + "x 这")
        self.assertLess(time.perf_counter() - start, 0.5)
        self.assertEqual([x.char for x in found], ["这"])

    def test_single_line_triple_backtick_span_is_not_a_fence(self):
        found = scan.find_simplified("```x``` 說明\n這裡有数字\n")
        self.assertEqual([(x.line, x.char) for x in found], [(2, "数")])

    def test_lines_filter(self):
        text = "数\n这\n"
        self.assertEqual([x.line for x in scan.find_simplified(text, {2})], [2])

    def test_gate(self):
        self.assertTrue(scan.is_traditional_doc("這份文件"))
        self.assertFalse(scan.is_traditional_doc("这份文件全部是简体"))
        self.assertFalse(scan.is_traditional_doc("台北 公里 干"))
        self.assertFalse(scan.is_traditional_doc("```\n這\n```"))

    def test_mask_keeps_length_and_lines(self):
        text = "a `b` https://x.y/z\n~~~\n這\n~~~\n後"
        m = scan.mask(text)
        self.assertEqual(len(m), len(text))
        self.assertEqual(m.count("\n"), text.count("\n"))
        self.assertNotIn("這", m)
        self.assertIn("後", m)

    def test_same_char_reported_once_per_line(self):
        f = scan.find_simplified("数发数发\n数")
        self.assertEqual(
            [(x.line, x.char) for x in f], [(1, "数"), (1, "发"), (2, "数")]
        )

    def test_tilde_fence_not_closed_by_backtick_fence(self):
        text = "~~~\n```\n这\n~~~\n这"
        self.assertEqual([x.line for x in scan.find_simplified(text)], [5])
