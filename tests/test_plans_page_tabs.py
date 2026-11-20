"""The plans page lists customer plans only: no tab strip and no reseller panel, for the owner and for a shop."""
import re
import unittest
from types import SimpleNamespace as NS

from app.api.app import templates


def render(*, admin: bool, tab: str | None = None) -> str:
    request = NS(url=NS(path="/plans"), query_params={"tab": tab} if tab else {}, state=NS(), cookies={}, headers={})
    return templates.env.get_template("plans.html").render(
        request=request, staff={"role": "admin"}, is_platform_admin=admin, values={}, plans=[],
        csp_nonce="n", csrf_token="T", pg_limit_cards=[], service_addon_packs=[],
    )


def panel_tag(html: str, name: str) -> str | None:
    match = re.search(rf'<div data-plans-panel="{name}"[^>]*>', html)
    return match.group(0) if match else None


class PlansPageTests(unittest.TestCase):
    def test_owner_and_shop_see_the_customer_plans_without_tabs_or_a_reseller_panel(self):
        for admin in (True, False):
            for tab in (None, "resellers"):
                html = render(admin=admin, tab=tab)
                self.assertNotIn("data-plans-tabs", html)
                self.assertNotIn("plans-tabs.js", html)
                self.assertIsNone(panel_tag(html, "resellers"))
                self.assertNotIn('id="reseller-plans"', html)
                self.assertNotIn("hidden", panel_tag(html, "users"))
                self.assertEqual(html.count("<div"), html.count("</div>"))


if __name__ == "__main__":
    unittest.main()
