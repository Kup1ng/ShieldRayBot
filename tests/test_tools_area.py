"""The «ابزار و پاکسازی» area: its list shows only the tools the viewer's own routes admit, and the sidebar
follows the same rule."""

from __future__ import annotations

from sqlalchemy import update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import ResellerProfile
from tests.test_update_owner_only import OWNER_SESSION, SHOP_SESSION, RoutesHarness

ORDER_CLEANUP = "/finance?tab=orders&settings=purge"
OWNER_TOOLS = ["/service-cleanup", ORDER_CLEANUP, "/trial-users", "/tools/health", "/tools/maintenance", "/settings?tab=backup"]


class ToolsAreaHarness(RoutesHarness):
    async def get(self, session_payload: dict, path: str):
        cookie = f"session={self.signer.dumps(session_payload)}"
        return await self.client.get(path, headers={"cookie": cookie})

    async def grant_shop(self, *permissions: str) -> None:
        async with async_sessionmaker(self.engine)() as session:
            await session.execute(
                update(ResellerProfile).where(ResellerProfile.user_id == 5)
                .values(web_permissions=",".join(permissions), bot_permissions=",".join(permissions))
            )
            await session.commit()

    async def rows(self, session_payload: dict) -> list[str]:
        response = await self.get(session_payload, "/api/panel/tools")
        self.assertEqual(response.status_code, 200, response.text)
        return [row["href"] for section in response.json()["sections"] for row in section["rows"]]

    async def sidebar_ids(self, session_payload: dict) -> list[str]:
        session = (await self.get(session_payload, "/api/panel/session")).json()
        return [item["id"] for section in session["nav"] for item in section["items"]]


class ToolsListTests(ToolsAreaHarness):
    async def test_the_owner_sees_every_tool_grouped(self) -> None:
        response = await self.get(OWNER_SESSION, "/api/panel/tools")
        sections = response.json()["sections"]
        self.assertEqual([section["label"] for section in sections], ["پاکسازی", "کاربران تست", "نگهداری"])
        self.assertEqual(await self.rows(OWNER_SESSION), OWNER_TOOLS)
        first = sections[0]["rows"][0]
        self.assertEqual(set(first), {"key", "label", "href", "description", "icon"})
        self.assertTrue(first["icon"].startswith("solar:"))

    async def test_a_shop_sees_only_the_tools_its_permissions_open(self) -> None:
        await self.grant_shop("dashboard", "service_cleanup")
        self.assertEqual(await self.rows(SHOP_SESSION), ["/service-cleanup"])

    async def test_a_shop_with_no_tool_is_refused_and_has_no_menu_entry(self) -> None:
        await self.grant_shop("dashboard", "orders")
        self.assertEqual((await self.get(SHOP_SESSION, "/tools")).status_code, 403)
        self.assertEqual((await self.get(SHOP_SESSION, "/api/panel/tools")).status_code, 403)
        self.assertNotIn("tools", await self.sidebar_ids(SHOP_SESSION))

    async def test_backup_and_order_cleanup_stay_hidden_from_a_shop_without_their_rights(self) -> None:
        await self.grant_shop("dashboard", "orders", "payments", "shop_settings", "service_cleanup")
        rows = await self.rows(SHOP_SESSION)
        self.assertNotIn("/settings?tab=backup", rows)
        self.assertNotIn(ORDER_CLEANUP, rows)
        await self.grant_shop("dashboard", "orders", "payments", "shop_settings", "orders_purge")
        self.assertEqual(await self.rows(SHOP_SESSION), [ORDER_CLEANUP])

    async def test_the_owner_pages_of_the_area_are_never_listed_for_a_shop(self) -> None:
        await self.grant_shop("dashboard", "service_cleanup", "trial_users", "trial_reset")
        rows = await self.rows(SHOP_SESSION)
        self.assertEqual(rows, ["/service-cleanup", "/trial-users"])


class ToolsSearchTests(ToolsAreaHarness):
    async def test_the_panel_search_finds_a_tool_under_its_area_only_for_viewers_who_may_open_it(self) -> None:
        found = (await self.get(OWNER_SESSION, "/panel-search?q=سلامت سیستم")).json()["results"]
        self.assertIn({"label": "سلامت سیستم", "where": "ابزار و پاکسازی", "href": "/tools/health"}, found)
        await self.grant_shop("dashboard", "orders")
        found = (await self.get(SHOP_SESSION, "/panel-search?q=پاکسازی سرویس")).json()["results"]
        self.assertFalse([hit for hit in found if hit["href"] in ("/service-cleanup", "/tools", "/tools/health")])


class ToolsSidebarTests(ToolsAreaHarness):
    async def test_the_entry_replaces_the_service_cleanup_item(self) -> None:
        ids = await self.sidebar_ids(OWNER_SESSION)
        self.assertIn("tools", ids)
        self.assertNotIn("service-cleanup", ids)
