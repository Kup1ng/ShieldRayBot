"""Phase 2 — web panel IA: which sections each role sees."""

from __future__ import annotations

import unittest


class Phase2NavAccordionTests(unittest.TestCase):
    def test_owner_gates_remain(self):
        from tests.sidebar_view import labels, sidebar

        self.assertIn("کاربران ربات", labels(sidebar("admin", owner=True)["shop"]))
        self.assertNotIn("کاربران ربات", labels(sidebar("admin")["shop"]))

if __name__ == "__main__":
    unittest.main()
