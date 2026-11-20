"""Alerts about the panel itself are marked as system alerts."""

from __future__ import annotations

import unittest


from app.services.notifications import PLATFORM_NOTIFY_PREFS, SYSTEM_NOTIFY_KEYS


class SystemAlertBadgeTests(unittest.TestCase):
    def test_system_keys_are_real_alerts(self) -> None:
        self.assertLessEqual(SYSTEM_NOTIFY_KEYS, {k for k, *_ in PLATFORM_NOTIFY_PREFS})


if __name__ == "__main__":
    unittest.main()
