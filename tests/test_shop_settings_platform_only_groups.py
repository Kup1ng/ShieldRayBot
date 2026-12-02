"""A shop's web settings never offer, save or import fields that only the platform Owner can use.

The panel link watchdog and its alerts run once for the one PasarGuard panel, and only the main
bot's Owner configures connection monitoring, so a shop value for these settings would change
nothing while looking like it does.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import ResellerSetting
from app.services.users import clear_settings_cache, get_all_settings
from app.services.ux20 import shop_bundle_allowed_setting_keys
from tests.test_update_owner_only import OWNER_SESSION, SHOP_SESSION, RoutesHarness

SHOP_ID = 5
PG_LINK_KEYS = ("pg_link_watchdog_enabled", "pg_link_alerts_enabled")
MONITOR_ADMIN_KEYS = (
    "connection_status_admin_title",
    "connection_status_account_prompt",
    "connection_status_name_prompt",
    "connection_status_order_prompt",
)


class PlatformOnlyGroupsHarness(RoutesHarness):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        clear_settings_cache()
        self.addCleanup(clear_settings_cache)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    async def form(self, payload: dict, path: str, data: dict[str, str]):
        cookie = f"session={self.signer.dumps(payload)}; csrf=token"
        headers = {"cookie": cookie, "x-csrf-token": "token", "origin": "http://panel.test"}
        return await self.client.post(path, headers=headers, data=data)

    async def field_keys(self, payload: dict, path: str) -> set[str]:
        """The settings fields a page's JSON offers (the React form saves each as ``s_<key>``).

        The Owner's payload lists ``groups``; the shop's lists ``sections``.
        """
        response = await self.call(payload, "GET", path)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        blocks = body["groups"] if "groups" in body else body["sections"]
        return {field["key"] for block in blocks for field in block["fields"]}

    async def stored(self, shop_id: int | None) -> dict[str, str]:
        clear_settings_cache()
        async with self.sessions() as session:
            return await get_all_settings(session, reseller_id=shop_id)

    async def shop_rows(self, keys: tuple[str, ...]) -> dict[str, str]:
        """The shop's own stored rows (defaults and platform values are not counted)."""
        async with self.sessions() as session:
            rows = await session.execute(
                select(ResellerSetting.key, ResellerSetting.value).where(
                    ResellerSetting.reseller_user_id == SHOP_ID, ResellerSetting.key.in_(keys)
                )
            )
            return dict(rows.all())


class ShopNotificationsTabTests(PlatformOnlyGroupsHarness):
    async def test_shop_page_does_not_offer_panel_link_switches(self) -> None:
        keys = await self.field_keys(SHOP_SESSION, "/api/panel/shop-settings?tab=notifications")
        self.assertFalse(keys & set(PG_LINK_KEYS))
        # The shop's own customer alert settings stay.
        self.assertIn("user_alert_low_enabled", keys)

    async def test_forged_shop_save_does_not_store_panel_link_switches(self) -> None:
        data = {f"s_{key}": "1" for key in PG_LINK_KEYS}
        response = await self.form(SHOP_SESSION, "/shop-settings?tab=notifications", data)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(await self.shop_rows(PG_LINK_KEYS), {})

    async def test_owner_still_edits_panel_link_switches(self) -> None:
        keys = await self.field_keys(OWNER_SESSION, "/api/panel/settings?tab=notifications")
        self.assertTrue(set(PG_LINK_KEYS) <= keys)


class ShopMessagesTabTests(PlatformOnlyGroupsHarness):
    async def test_shop_page_shows_customer_status_texts_but_not_monitor_admin_prompts(self) -> None:
        keys = await self.field_keys(SHOP_SESSION, "/api/panel/shop-settings?tab=messages")
        self.assertIn("connection_status_title", keys)
        self.assertFalse(keys & set(MONITOR_ADMIN_KEYS))

    async def test_forged_shop_save_does_not_store_monitor_admin_prompts(self) -> None:
        data = {f"s_{key}": "<b>forged</b>" for key in MONITOR_ADMIN_KEYS}
        response = await self.form(SHOP_SESSION, "/shop-settings?tab=messages", data)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(await self.shop_rows(MONITOR_ADMIN_KEYS), {})

    async def test_owner_still_edits_monitor_admin_prompts(self) -> None:
        keys = await self.field_keys(OWNER_SESSION, "/api/panel/settings?tab=messages")
        self.assertTrue(set(MONITOR_ADMIN_KEYS) <= keys)

    async def test_owner_save_of_monitor_admin_prompt_is_stored(self) -> None:
        response = await self.form(
            OWNER_SESSION, "/settings?tab=messages", {"s_connection_status_name_prompt": "نام هاست؟"}
        )
        self.assertEqual(response.status_code, 303)
        self.assertEqual((await self.stored(None))["connection_status_name_prompt"], "نام هاست؟")


class ShopImportTests(PlatformOnlyGroupsHarness):
    async def test_shop_settings_import_may_not_write_platform_only_fields(self) -> None:
        allowed = shop_bundle_allowed_setting_keys()
        for key in (*PG_LINK_KEYS, *MONITOR_ADMIN_KEYS):
            self.assertNotIn(key, allowed)
