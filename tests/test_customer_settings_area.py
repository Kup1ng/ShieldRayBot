"""The «مشتری و سرویس» settings area: its own pages, menu and sidebar entry for the owner and a shop, holding the
quick links, limits, delivery and customer-service pages, which no longer sit in the bot settings menu."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ResellerProfile
from app.services.users import clear_settings_cache
from tests.test_update_owner_only import OWNER_SESSION, SHOP_SESSION, RoutesHarness

OWNER_CUSTOMER_PAGES = ["links", "limits", "naming", "qr", "guides", "service_import", "service_actions", "service_cancel"]
SHOP_CUSTOMER_PAGES = ["links", "limits", "naming", "qr", "guides", "service_actions", "service_cancel"]


def area_rows(pages: list[str]) -> list[str]:
    """The area menu: «سوالات متداول» sits in the «مشتری» group after the limits and opens its own page."""
    return [*pages[:2], "faq", *pages[2:]]


def menu_tabs(nav: list[dict[str, Any]]) -> list[str]:
    return [tab["key"] for group in nav for tab in group["tabs"]]


def sidebar_items(session: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["id"]: item for section in session["nav"] for item in section["items"]}


class AreaHarness(RoutesHarness):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        clear_settings_cache()

    async def limit_shop_to(self, raw: str) -> None:
        async with AsyncSession(bind=self.engine) as session:
            profile = await session.scalar(select(ResellerProfile).where(ResellerProfile.user_id == 5))
            profile.web_permissions = raw
            profile.bot_permissions = raw
            await session.commit()

    async def get_json(self, payload: dict[str, Any], path: str) -> dict[str, Any]:
        response = await self.call(payload, "GET", path)
        self.assertEqual(response.status_code, 200, path)
        return response.json()


class OwnerAreaTests(AreaHarness):
    async def test_the_area_list_opens_its_first_page_with_only_the_customer_and_service_menu(self) -> None:
        body = await self.get_json(OWNER_SESSION, "/api/panel/settings?tab=customer")
        self.assertEqual(body["tab"], "links")
        self.assertEqual(body["area"], {"key": "customer", "title": "مشتری و سرویس", "href": "/settings?tab=customer"})
        self.assertEqual([group["key"] for group in body["nav"]["groups"]], ["customer", "service"])
        self.assertEqual(menu_tabs(body["nav"]["groups"]), area_rows(OWNER_CUSTOMER_PAGES))
        for key in OWNER_CUSTOMER_PAGES:
            with self.subTest(key=key):
                page = await self.get_json(OWNER_SESSION, f"/api/panel/settings?tab={key}")
                self.assertEqual((page["tab"], page["area"]["key"]), (key, "customer"))

    async def test_the_bot_settings_menu_no_longer_holds_them(self) -> None:
        body = await self.get_json(OWNER_SESSION, "/api/panel/settings?tab=messages")
        self.assertEqual(body["area"], {"key": "bot", "title": "تنظیمات ربات", "href": "/settings"})
        tabs = menu_tabs(body["nav"]["groups"])
        self.assertIn("messages", tabs)
        self.assertEqual(set(tabs) & set(OWNER_CUSTOMER_PAGES), set())

    async def test_a_merged_page_opens_its_first_section_inside_the_area(self) -> None:
        body = await self.get_json(OWNER_SESSION, "/api/panel/settings?tab=delivery")
        self.assertEqual((body["tab"], body["area"]["key"]), ("naming", "customer"))
        body = await self.get_json(OWNER_SESSION, "/api/panel/settings?tab=identity")
        self.assertEqual((body["tab"], body["area"]["key"]), ("welcome", "bot"))

    async def test_a_shop_is_refused_the_owner_area(self) -> None:
        response = await self.call(SHOP_SESSION, "GET", "/api/panel/settings?tab=customer")
        self.assertNotEqual(response.status_code, 200)


class ShopAreaTests(AreaHarness):
    async def test_a_shop_with_the_settings_right_gets_its_own_area(self) -> None:
        body = await self.get_json(SHOP_SESSION, "/api/panel/shop-settings?tab=customer")
        self.assertEqual(body["tab"], "links")
        self.assertEqual(body["area"], {"key": "customer", "title": "مشتری و سرویس", "href": "/shop-settings?tab=customer"})
        self.assertEqual(menu_tabs(body["nav"]), area_rows(SHOP_CUSTOMER_PAGES))
        hrefs = {tab["key"]: tab["href"] for group in body["nav"] for tab in group["tabs"]}
        self.assertEqual(hrefs.pop("faq"), "/faq")
        self.assertTrue(all(href.startswith("/shop-settings?tab=") for href in hrefs.values()))
        bot = await self.get_json(SHOP_SESSION, "/api/panel/shop-settings?tab=messages")
        self.assertEqual(bot["area"], {"key": "bot", "title": "تنظیمات فروشگاه", "href": "/shop-settings"})
        self.assertEqual(set(menu_tabs(bot["nav"])) & set(SHOP_CUSTOMER_PAGES), set())

    async def test_a_shop_without_the_settings_right_neither_sees_nor_opens_it(self) -> None:
        await self.limit_shop_to("dashboard,orders")
        response = await self.call(SHOP_SESSION, "GET", "/api/panel/shop-settings?tab=customer")
        self.assertNotEqual(response.status_code, 200)
        items = sidebar_items(await self.get_json(SHOP_SESSION, "/api/panel/session"))
        self.assertNotIn("customer-settings", items)
        self.assertNotIn("settings", items)


class SidebarAndSearchTests(AreaHarness):
    async def test_each_area_has_its_own_sidebar_entry_lit_on_its_own_tabs(self) -> None:
        for payload, base in ((OWNER_SESSION, "/settings"), (SHOP_SESSION, "/shop-settings")):
            with self.subTest(base=base):
                session = await self.get_json(payload, "/api/panel/session")
                items = sidebar_items(session)
                ids = [item["id"] for section in session["nav"] for item in section["items"]]
                self.assertEqual(ids.index("customer-settings") + 1, ids.index("settings"))
                customer, bot = items["customer-settings"], items["settings"]
                self.assertEqual((customer["label"], customer["href"]), ("مشتری و سرویس", f"{base}?tab=customer"))
                self.assertEqual(bot["href"], base)
                for key in ("customer", "links", "limits", "naming", "delivery", "customer_services", "service_cancel"):
                    self.assertIn(key, customer["tabs"])
                    self.assertNotIn(key, bot["tabs"])
                for key in ("", "welcome", "messages", "notifications"):
                    self.assertIn(key, bot["tabs"])
                    self.assertNotIn(key, customer["tabs"])

    async def test_the_panel_search_names_the_new_area(self) -> None:
        found = (await self.get_json(OWNER_SESSION, "/panel-search?q=لینک‌های سریع"))["results"]
        self.assertIn({"label": "لینک‌های سریع", "where": "مشتری و سرویس › مشتری", "href": "/settings?tab=links"}, found)
        found = (await self.get_json(SHOP_SESSION, "/panel-search?q=لینک‌های سریع"))["results"]
        self.assertIn({"label": "لینک‌های سریع", "where": "مشتری و سرویس › مشتری", "href": "/shop-settings?tab=links"}, found)
        await self.limit_shop_to("dashboard,orders")
        found = (await self.get_json(SHOP_SESSION, "/panel-search?q=لینک‌های سریع"))["results"]
        self.assertFalse([hit for hit in found if "settings" in hit["href"]])
