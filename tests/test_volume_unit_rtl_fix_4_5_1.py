"""Volume column: unit on visual left (RTL) + no row-separator overlap."""

from __future__ import annotations

import unittest
from pathlib import Path

from app.services.formatting import format_bytes, format_bytes_ratio

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "app/web/static/panel.css").read_text(encoding="utf-8")
GB = 1024**3


class VolumeFormatterContract(unittest.TestCase):
    def test_logical_order_number_then_unit(self):
        """String order stays number→unit (Telegram/bot); CSS places unit left."""
        self.assertEqual(format_bytes(10 * GB), "10 گیگ")
        self.assertEqual(format_bytes_ratio(int(1.12 * GB), 10 * GB), "1.12 / 10 گیگ")
        self.assertEqual(format_bytes_ratio(int(1.12 * GB), 0), "1.12 / ∞ گیگ")


if __name__ == "__main__":
    unittest.main()
