"""PasarGuard users menu label and the reseller list's panel usage snapshot."""

from __future__ import annotations

import unittest

GB = 1024**3


class VpnLabelRemovalTests(unittest.TestCase):
    def test_pg_users_label_has_no_vpn(self):
        from app.bot.keyboards import _pg_submenu_entries

        labels = [t for _, t in _pg_submenu_entries()]
        self.assertIn("👥 کاربران", labels)
        self.assertTrue(all("VPN" not in t for t in labels))

    def test_nav_pg_prefers_pg_users_label(self):
        from pathlib import Path

        src = Path("app/bot/handlers/reply_nav.py").read_text(encoding="utf-8")
        self.assertIn("NAV_ADMIN_PG", src)
        self.assertIn("_pg_submenu_entries", src)


class AdminUsageSnapshotTests(unittest.TestCase):
    def test_snapshot_users_and_traffic(self):
        from app.services.pg_overview import admin_usage_snapshot

        snap = admin_usage_snapshot(
            {
                "total_users": 12,
                "max_users": 50,
                "used_traffic": 2 * GB,
                "data_limit": 10 * GB,
                "lifetime_used_traffic": 15 * GB,
            }
        )
        self.assertTrue(snap["ready"])
        self.assertIn("12", snap["users_text"])
        self.assertIn("50", snap["users_text"])
        self.assertIsNotNone(snap["lifetime_text"])

    def test_resellers_template_shows_usage(self):
        from pathlib import Path

        resellers = Path("app/web/templates/resellers.html").read_text(encoding="utf-8")
        self.assertIn("reseller_usage", resellers)
        self.assertIn("users_text", resellers)
        self.assertIn("traffic_text", resellers)
        self.assertIn("کاربران", resellers)
        self.assertIn("حجم", resellers)


if __name__ == "__main__":
    unittest.main()
