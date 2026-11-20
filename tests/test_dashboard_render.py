"""The dashboard's KPI links follow the staff member's permissions."""

from __future__ import annotations

import unittest


class DashboardRenderTests(unittest.TestCase):
    def test_kpi_links_follow_the_staff_permissions(self) -> None:
        from app.api.home_pages import kpi_links

        self.assertEqual(kpi_links({"role": "admin", "permissions": []}), {"payments": True, "tickets": True})
        shop_staff = {"role": "reseller", "bot_user_id": 9, "reseller_id": 5, "permissions": ["tickets"]}
        self.assertEqual(kpi_links(shop_staff), {"payments": False, "tickets": True})
        self.assertEqual(kpi_links(None), {"payments": False, "tickets": False})


