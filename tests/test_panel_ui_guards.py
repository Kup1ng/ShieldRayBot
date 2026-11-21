"""Guardrails against UI regressions that keep coming back."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class DeleteButtonAndKebabTests(unittest.TestCase):
    def test_update_copy_says_a_few_minutes(self):
        py = (ROOT / "app/services/panel_update.py").read_text(encoding="utf-8")
        self.assertIn("چند دقیقه", py)
        self.assertNotIn("۲ تا ۳ دقیقه", py)


if __name__ == "__main__":
    unittest.main()
