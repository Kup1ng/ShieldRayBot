"""Resellers/users risk-tag filter is a dropdown under the list title — not pills."""

from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ColorTagFilterDropdownTests(unittest.TestCase):

    def test_js_navigates_on_change(self):
        js = (ROOT / "app/web/static/panel.js").read_text(encoding="utf-8")
        self.assertIn("data-color-tag-nav", js)
        self.assertIn("window.location.assign", js)


if __name__ == "__main__":
    unittest.main()
