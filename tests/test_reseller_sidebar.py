"""A shop owner's «کیف پول من» sits in the bot section of the sidebar; a shop has no representatives entry."""

from __future__ import annotations

import re
import unittest
from types import SimpleNamespace

from app.api.app import templates


def sidebar(**ctx) -> dict[str, list[str]]:
    """Item labels per sidebar section, in order."""
    request = SimpleNamespace(query_params={}, url=SimpleNamespace(path="/home"), state=SimpleNamespace())
    html = templates.env.get_template("base.html").render(request=request, path="/home", app_version="t", **ctx)
    sections = {}
    for section_id, name in (("nav-panel-system", "web"), ("nav-panel-shop", "bot")):
        part = html.split(f'id="{section_id}"')[1].split('<div class="nav-section')[0].split("</nav>")[0]
        sections[name] = re.findall(r'class="nav-item[^"]*"[^>]*>\s*<svg[^>]*>.*?</svg>\s*<span>([^<]+)</span>', part, re.S)
    return sections


RESELLER = {"role": "reseller", "permissions": ["dashboard", "shop_settings"]}


class ResellerSidebarTests(unittest.TestCase):
    def test_wallet_is_second_in_the_bot_section(self) -> None:
        nav = sidebar(staff=RESELLER)
        self.assertEqual(nav["bot"][:2], ["نمای کلی فروشگاه", "کیف پول من"])
        self.assertNotIn("کیف پول من", nav["web"])

    def test_a_shop_never_sees_a_representatives_entry(self) -> None:
        nav = sidebar(staff=RESELLER)
        self.assertNotIn("نمایندگان من", nav["bot"] + nav["web"])
        self.assertIn("کیف پول من", nav["bot"])

    def test_the_owner_has_no_shop_wallet_of_their_own(self) -> None:
        nav = sidebar(staff={"role": "admin", "permissions": []},
                      is_owner=True)
        self.assertNotIn("کیف پول من", nav["bot"] + nav["web"])
        self.assertIn("نمایندگان", nav["bot"])

    def test_settings_is_the_last_bot_item(self) -> None:
        owner = sidebar(staff={"role": "admin", "permissions": []}, is_owner=True)
        self.assertEqual(owner["bot"][-1], "تنظیمات ربات")
        shop = sidebar(staff=RESELLER)
        self.assertEqual(shop["bot"][-1], "تنظیمات فروشگاه")


if __name__ == "__main__":
    unittest.main()
