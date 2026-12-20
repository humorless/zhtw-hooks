from __future__ import annotations

import unittest

from zhtw_hooks import tables


class TablesTest(unittest.TestCase):
    def test_flags_simplified_only(self):
        s = tables.simplified()
        for ch, first in [("数", "數"), ("这", "這"), ("们", "們")]:
            self.assertEqual(s[ch][0], first)
        self.assertEqual(s["发"], ["發", "髮"])

    def test_never_flags_shared_forms(self):
        s = tables.simplified()
        for ch in "干后里台只面云范准系着么擾皇公隻堃喆":
            self.assertNotIn(ch, s)

    def test_traditional_only(self):
        t = tables.traditional_only()
        for ch in "這們數發":
            self.assertIn(ch, t)
        for ch in "台干后里只":
            self.assertNotIn(ch, t)


if __name__ == "__main__":
    unittest.main()
