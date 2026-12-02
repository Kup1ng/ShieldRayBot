"""«متغیرهای پیام» is a tab of the bot settings, shown only to roles that can open it."""

from __future__ import annotations

import unittest


import httpx
from fastapi import FastAPI, HTTPException

from app.api.message_variables_pages import register_message_variables_pages
from app.services.authz import authz_from_staff, can_shop
from app.services.resellers import RESELLER_SETTINGS_TABS
from app.services.settings_tab_groups import (
    MESSAGE_VARIABLES_TAB_KEY,
    can_open_message_variables,
    group_settings_tabs,
    tabs_with_message_variables,
)
from app.services.users import SETTINGS_TABS

OWNER = {
    "role": "admin",
    "permissions": [],
    "web_owner": True,
}
SHOP_WITH_RIGHT = {"role": "reseller", "permissions": ["shop_settings"], "bot_user_id": 5}
SHOP_WITHOUT_RIGHT = {"role": "reseller", "permissions": ["plans", "orders"], "bot_user_id": 5}
SHOP_NO_PERMISSIONS = {"role": "reseller", "permissions": [], "bot_user_id": 5}


class VisibilityMirrorsTheRouteTests(unittest.TestCase):
    def test_the_tab_follows_exactly_the_right_the_page_requires(self):
        for staff, expected in (
            (OWNER, True),
            (SHOP_WITH_RIGHT, True),
            (SHOP_WITHOUT_RIGHT, False),
            (SHOP_NO_PERMISSIONS, False),
        ):
            self.assertEqual(can_open_message_variables(staff), expected, staff)
            self.assertEqual(can_open_message_variables(staff), can_shop(authz_from_staff(staff), "shop_settings"))

    def test_a_role_without_the_right_keeps_exactly_its_tabs(self):
        self.assertEqual(tabs_with_message_variables(SETTINGS_TABS, SHOP_WITHOUT_RIGHT), list(SETTINGS_TABS))
        self.assertEqual(tabs_with_message_variables(RESELLER_SETTINGS_TABS, SHOP_NO_PERMISSIONS), list(RESELLER_SETTINGS_TABS))

    def test_the_input_list_is_never_modified(self):
        original = list(SETTINGS_TABS)
        tabs_with_message_variables(SETTINGS_TABS, OWNER)
        self.assertEqual(list(SETTINGS_TABS), original)


class GroupingTests(unittest.TestCase):
    def test_it_joins_the_texts_group_last_and_opens_its_own_page(self):
        for tabs, staff in ((SETTINGS_TABS, OWNER), (RESELLER_SETTINGS_TABS, SHOP_WITH_RIGHT)):
            groups = group_settings_tabs(tabs_with_message_variables(tabs, staff), "welcome")
            texts = next(group for group in groups if group.key == "texts")
            self.assertEqual(texts.tabs[-1].key, MESSAGE_VARIABLES_TAB_KEY)
            self.assertEqual(texts.tabs[-1].href, "/message-variables")
            self.assertEqual([t.href for t in texts.tabs[:-1]], [None] * (len(texts.tabs) - 1))

    def test_every_tab_still_appears_exactly_once_and_no_group_is_added(self):
        for tabs, staff in ((SETTINGS_TABS, OWNER), (RESELLER_SETTINGS_TABS, SHOP_WITH_RIGHT)):
            before = group_settings_tabs(tabs, "welcome")
            after = group_settings_tabs(tabs_with_message_variables(tabs, staff), "welcome")
            keys = [s.key for group in after for tab in group.tabs for s in (tab.sections or (tab,))]
            self.assertEqual(len(keys), len(set(keys)))
            self.assertEqual(sorted(keys), sorted([*(k for k, _ in tabs), MESSAGE_VARIABLES_TAB_KEY]))
            self.assertEqual([g.key for g in before], [g.key for g in after])

    def test_on_the_variables_page_the_texts_group_and_its_tab_are_active(self):
        groups = group_settings_tabs(tabs_with_message_variables(SETTINGS_TABS, OWNER), MESSAGE_VARIABLES_TAB_KEY)
        self.assertEqual([g.key for g in groups if g.is_active], ["texts"])


class VariablesPageTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from app.api.panel_catalog_api import register_panel_catalog_api

        self.staff: dict = {}

        def require_perm(perm: str):
            async def _dep() -> dict:
                if not can_shop(authz_from_staff(self.staff), perm):
                    raise HTTPException(status_code=403)
                return self.staff

            return _dep

        async def get_db():
            yield None

        app = FastAPI()
        register_message_variables_pages(
            app, require_perm=require_perm, require_admin=lambda: self.staff, get_db=get_db
        )
        register_panel_catalog_api(
            app,
            require_staff=lambda: self.staff,
            require_admin=lambda: self.staff,
            require_perm=require_perm,
            get_db=get_db,
        )
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    async def asyncTearDown(self):
        await self.client.aclose()

    async def _get(self, staff: dict, url: str = "/api/panel/message-variables"):
        self.staff.clear()
        self.staff.update(staff)
        return await self.client.get(url)

    @staticmethod
    def _tabs(response) -> list[dict]:
        return [tab for group in response.json()["tab_groups"] for tab in group["tabs"]]

    async def test_owner_page_leads_back_to_the_bot_settings_list(self):
        response = await self._get(OWNER)
        self.assertEqual(response.status_code, 200)
        tabs = self._tabs(response)
        hrefs = {tab["key"]: tab["href"] for tab in tabs}
        self.assertEqual(hrefs["welcome"], "/settings?tab=welcome")
        self.assertEqual(hrefs["messages"], "/settings?tab=messages")
        # Naming belongs to the «مشتری و سرویس» area, whose menu this page does not show.
        self.assertNotIn("naming", hrefs)
        self.assertEqual(hrefs[MESSAGE_VARIABLES_TAB_KEY], "/message-variables")
        self.assertEqual([tab["key"] for tab in tabs if tab["active"]], [MESSAGE_VARIABLES_TAB_KEY])
        self.assertFalse(any("/shop-settings" in tab["href"] for tab in tabs))
        self.assertEqual(response.json()["title"], "تنظیمات ربات")

    async def test_shop_owner_page_leads_back_to_the_shop_settings_list(self):
        response = await self._get(SHOP_WITH_RIGHT)
        self.assertEqual(response.status_code, 200)
        tabs = self._tabs(response)
        hrefs = {tab["key"]: tab["href"] for tab in tabs}
        self.assertEqual(hrefs["welcome"], "/shop-settings?tab=welcome")
        self.assertEqual(hrefs[MESSAGE_VARIABLES_TAB_KEY], "/message-variables")
        self.assertFalse(any(tab["href"].startswith("/settings?tab=") for tab in tabs))
        self.assertEqual(response.json()["title"], "تنظیمات فروشگاه")

    async def test_a_role_without_the_right_cannot_open_the_page_or_its_data(self):
        for staff in (SHOP_WITHOUT_RIGHT, SHOP_NO_PERMISSIONS):
            self.assertEqual((await self._get(staff)).status_code, 403, staff)
            self.assertEqual((await self._get(staff, "/message-variables")).status_code, 403, staff)

    async def test_owner_only_variables_stay_hidden_from_a_shop(self):
        def tokens(response) -> set[str]:
            return {v["token"] for g in response.json()["groups"] for v in g["vars"]}

        owner = tokens(await self._get(OWNER))
        shop = tokens(await self._get(SHOP_WITH_RIGHT))
        self.assertGreater(len(owner), len(shop))
        self.assertTrue(shop < owner)


if __name__ == "__main__":
    unittest.main()
