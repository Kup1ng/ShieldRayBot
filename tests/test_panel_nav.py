"""Web panel navigation registry: items per role, active item, real routes and Mini App shortcuts."""

from __future__ import annotations

import unittest


from app.api.app import create_api_app
from app.services.guide_catalog import TOPICS
from app.services.panel_nav import (
    MINIAPP_OWNER_SHORTCUTS,
    MINIAPP_RESELLER_SHORTCUTS,
    NavViewer,
    build_sidebar,
    miniapp_shortcuts,
)

def viewer(role: str = "admin", *, perms: tuple[str, ...] = (), owner: bool = False,
           marketing: tuple[str, ...] = (), tools: tuple[tuple[str, str], ...] = ()) -> NavViewer:
    return NavViewer(role=role, perms=frozenset(perms), is_owner=owner, marketing_hrefs=marketing, tool_links=tools)


OWNER = viewer(owner=True, marketing=("/loyalty?tab=overview", "/broadcast"),
               tools=(("پاکسازی سرویس‌ها", "/service-cleanup"),))
RESELLER = viewer("reseller", perms=("dashboard", "orders", "plans", "tickets", "shop_settings"),
                  marketing=("/catalog-discounts",))


def labels(v: NavViewer, path: str = "/home", tab: str = "") -> dict[str, list[str]]:
    return {s.key: [i.label for i in s.items] for s in build_sidebar(v, path=path, tab=tab)}


def active(v: NavViewer, path: str, tab: str = "") -> list[str]:
    return [i.label for s in build_sidebar(v, path=path, tab=tab) for i in s.items if i.active]


class SidebarPerRoleTests(unittest.TestCase):
    def test_owner_sees_system_shop_and_pasarguard_connection_in_order(self) -> None:
        nav = labels(OWNER)
        self.assertEqual(nav["system"], ["داشبورد", "مرکز اقدام", "تنظیمات سیستم"])
        self.assertEqual(nav["shop"], ["نمای کلی فروشگاه", "کاربران ربات", "نمایندگان", "مالی", "پلن‌ها", "پشتیبانی",
                                       "پیام گروهی", "بازاریابی", "ابزار و پاکسازی", "گزارش کارکنان", "مشتری و سرویس", "تنظیمات ربات"])
        self.assertEqual(nav["pg"], ["تست اتصال سرویس"])

    def test_reseller_gets_an_account_section_and_only_shop_items(self) -> None:
        sections = build_sidebar(RESELLER, path="/home")
        self.assertEqual([s.label for s in sections], ["حساب", "فروشگاه"])
        nav = labels(RESELLER)
        self.assertEqual(nav["system"], ["داشبورد", "مرکز اقدام", "حساب و امنیت"])
        self.assertEqual(nav["shop"][:4], ["نمای کلی فروشگاه", "کیف پول من", "مشتریان", "مالی"])
        self.assertEqual(nav["shop"][-1], "تنظیمات فروشگاه")
        for owner_only in ("تنظیمات سیستم", "کاربران ربات", "نمایندگان", "نمایندگان من", "تنظیمات ربات", "تست اتصال سرویس"):
            self.assertNotIn(owner_only, nav["system"] + nav["shop"])

    def test_missing_permission_hides_the_item(self) -> None:
        nav = labels(viewer("reseller", perms=("dashboard",)))
        for hidden in ("مالی", "پلن‌ها", "پشتیبانی", "تنظیمات فروشگاه", "نمایندگان من", "بازاریابی"):
            self.assertNotIn(hidden, nav["shop"])

    def test_no_item_appears_twice_for_any_role(self) -> None:
        for v in (OWNER, RESELLER):
            items = [i.label for s in build_sidebar(v, path="/home") for i in s.items]
            self.assertEqual(len(items), len(set(items)), items)

    def test_marketing_entry_opens_the_marketing_list(self) -> None:
        item = next(i for s in build_sidebar(RESELLER, path="/home") for i in s.items if i.key == "marketing")
        self.assertEqual(item.href, "/marketing")


class ActiveItemTests(unittest.TestCase):
    def test_bot_connection_tab_is_part_of_system_settings(self) -> None:
        self.assertEqual(active(OWNER, "/settings", "bot"), ["تنظیمات سیستم"])

    def test_bot_and_system_settings_tabs_light_their_own_entry(self) -> None:
        self.assertEqual(active(OWNER, "/settings", "messages"), ["تنظیمات ربات"])
        self.assertEqual(active(OWNER, "/settings", "backup"), ["تنظیمات سیستم"])
        self.assertEqual(active(OWNER, "/security"), ["تنظیمات سیستم"])
        self.assertEqual(active(OWNER, "/message-variables"), ["تنظیمات ربات"])

    def test_customer_and_service_pages_light_their_own_entry_not_bot_settings(self) -> None:
        for tab in ("customer", "links", "limits", "delivery", "naming", "qr", "guides", "customer_services", "service_cancel"):
            with self.subTest(tab=tab):
                self.assertEqual(active(OWNER, "/settings", tab), ["مشتری و سرویس"])
                self.assertEqual(active(RESELLER, "/shop-settings", tab), ["مشتری و سرویس"])
        self.assertEqual(active(RESELLER, "/shop-settings", "messages"), ["تنظیمات فروشگاه"])
        self.assertEqual(active(RESELLER, "/shop-settings"), ["تنظیمات فروشگاه"])

    def test_the_customer_entry_opens_its_list_for_each_role(self) -> None:
        def entry(v):
            return next(i for s in build_sidebar(v, path="/home") for i in s.items if i.label == "مشتری و سرویس")

        self.assertEqual(entry(OWNER).href, "/settings?tab=customer")
        self.assertEqual(entry(RESELLER).href, "/shop-settings?tab=customer")
        self.assertNotIn("مشتری و سرویس", labels(viewer("reseller", perms=("dashboard",)))["shop"])

    def test_marketing_pages_light_the_marketing_entry(self) -> None:
        self.assertEqual(active(OWNER, "/loyalty"), ["بازاریابی"])

    def test_group_messages_have_their_own_entry_in_the_shop_section(self) -> None:
        self.assertEqual(active(OWNER, "/broadcast"), ["پیام گروهی"])
        shop = viewer("reseller", perms=("broadcast",), marketing=("/shop-broadcast",))
        items = {i.key: i for s in build_sidebar(shop, path="/shop-broadcast") for i in s.items}
        self.assertEqual(items["broadcast"].href, "/shop-broadcast")
        self.assertTrue(items["broadcast"].active)
        # A shop whose only marketing page is group messages gets no empty «بازاریابی» entry.
        self.assertNotIn("marketing", items)

    def test_campaigns_light_marketing_for_staff_without_group_messages(self) -> None:
        campaigns_only = viewer("reseller", perms=("campaigns",), marketing=("/campaigns",))
        self.assertEqual(active(campaigns_only, "/campaigns"), ["بازاریابی"])
        both = viewer("reseller", perms=("campaigns", "broadcast"), marketing=("/campaigns", "/shop-broadcast"))
        self.assertEqual(active(both, "/campaigns"), ["پیام گروهی"])
        self.assertNotIn("بازاریابی", labels(both)["shop"])

    def test_group_messages_entry_follows_the_route_guard(self) -> None:
        self.assertNotIn("پیام گروهی", labels(RESELLER)["shop"])

    def test_finance_subpages_light_finance(self) -> None:
        self.assertEqual(active(OWNER, "/service-cancellations"), ["مالی"])


def _get_routes() -> set[str]:
    app = create_api_app()
    return {r.path for r in app.routes if "GET" in (getattr(r, "methods", None) or set())}


class MyPricesItemTests(unittest.TestCase):
    SHOP = viewer("reseller", perms=("dashboard", "my_prices"))

    def test_a_shop_with_the_permission_sees_my_prices_after_its_wallet(self) -> None:
        nav = labels(self.SHOP)["shop"]
        self.assertEqual(nav[:3], ["نمای کلی فروشگاه", "کیف پول من", "قیمت‌های من"])

    def test_a_shop_without_the_permission_and_the_owner_do_not(self) -> None:
        self.assertNotIn("قیمت‌های من", labels(viewer("reseller", perms=("dashboard", "orders")))["shop"])
        self.assertNotIn("قیمت‌های من", labels(OWNER)["shop"])

    def test_the_item_is_lit_on_its_page_and_has_a_route(self) -> None:
        self.assertEqual(active(self.SHOP, "/my-prices"), ["قیمت‌های من"])
        item = next(i for s in build_sidebar(self.SHOP, path="/home") for i in s.items if i.key == "my_prices")
        self.assertIn(item.href, _get_routes())


class RealRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.routes = _get_routes()

    def test_every_sidebar_link_has_a_route(self) -> None:
        for v in (OWNER, RESELLER):
            for section in build_sidebar(v, path="/home"):
                for item in section.items:
                    self.assertIn(item.href.split("?")[0], self.routes, item.label)

    def test_every_guide_topic_opens_a_real_panel_page(self) -> None:
        for slug, topic in TOPICS.items():
            path = str(topic.get("panel") or "").split("?")[0].rstrip("/") or "/"
            self.assertIn(path, self.routes, slug)


class MiniAppShortcutTests(unittest.TestCase):
    def test_shortcuts_use_the_sidebar_labels_and_keep_their_ids(self) -> None:
        owner = miniapp_shortcuts(MINIAPP_OWNER_SHORTCUTS)
        self.assertEqual([s["id"] for s in owner], ["resellers", "finance", "users", "tickets", "dashboard"])
        self.assertEqual([s["label"] for s in owner], ["نمایندگان", "مالی", "کاربران ربات", "پشتیبانی", "نمای کلی فروشگاه"])
        shop = miniapp_shortcuts(MINIAPP_RESELLER_SHORTCUTS)
        self.assertEqual([(s["id"], s["path"]) for s in shop],
                         [("home", "/home"), ("finance", "/finance"), ("tickets", "/tickets"), ("shop", "/shop-settings")])


if __name__ == "__main__":
    unittest.main()
