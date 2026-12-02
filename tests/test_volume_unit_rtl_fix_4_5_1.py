"""Volume text keeps the number before the unit (the visual order is the page's job)."""

from __future__ import annotations

import unittest

from app.services.formatting import format_bytes, format_bytes_ratio

GB = 1024**3


class VolumeFormatterContract(unittest.TestCase):
    def test_logical_order_number_then_unit(self):
        """String order stays number→unit, as the bot sends it."""
        self.assertEqual(format_bytes(10 * GB), "10 گیگ")
        self.assertEqual(format_bytes_ratio(int(1.12 * GB), 10 * GB), "1.12 / 10 گیگ")
        self.assertEqual(format_bytes_ratio(int(1.12 * GB), 0), "1.12 / ∞ گیگ")


if __name__ == "__main__":
    unittest.main()
