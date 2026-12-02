"""A shop owner's «کیف پول من» sits in the bot section of the sidebar; a shop has no representatives entry."""

from __future__ import annotations

import unittest

from app.services.panel_nav import build_sidebar, viewer_from_context


def sidebar(*, staff: dict, is_owner: bool = False) -> dict[str, list[str]]:
    """Item labels per sidebar section, in order: ``web`` (the panel itself) and ``bot`` (the shop)."""
    viewer = viewer_from_context(staff, is_owner=is_owner, marketing_sections=())
    sections = {section.key: [item.label for item in section.items] for section in build_sidebar(viewer, path="/home")}
    return {"web": sections.get("system", []), "bot": sections.get("shop", [])}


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
