"""The marketing area opens on a list of exactly the sections a role may open (DESIGN.md, «Settings areas»)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi import FastAPI, HTTPException

from app.api import spa_pages
from app.api.marketing_pages import HUB_API_PATH, register_marketing_pages
from app.services.marketing_nav import (
    SECTION_DESCRIPTIONS,
    SECTION_ICONS,
    marketing_hub_sections,
    marketing_sections,
)
from app.services.panel_nav import MARKETING_LIST_HREF, build_sidebar, viewer_from_context

OWNER = {"role": "admin", "permissions": [], "web_owner": True}
SHOP_DISCOUNTS_ONLY = {"role": "reseller", "permissions": ["catalog_discounts"], "bot_user_id": 5}
SHOP_NOTHING = {"role": "reseller", "permissions": [], "bot_user_id": 6}


def hrefs(sections) -> list[str]:
    return [row.href for section in sections for row in section.rows]


class MarketingListServiceTests(unittest.TestCase):
    def test_owner_rows_are_the_owner_sections_with_description_and_icon(self) -> None:
        sections = marketing_sections(OWNER)
        hub = marketing_hub_sections(sections)
        # Group messages (with the campaigns merged into them) are a sidebar entry of their own, not a list row.
        listed = [s.href for s in sections if s.href not in ("/broadcast", "/shop-broadcast", "/campaigns")]
        self.assertEqual(sorted(hrefs(hub)), sorted(listed))
        for section in hub:
            for row in section.rows:
                self.assertTrue(row.description and row.icon, row.label)

    def test_a_shop_sees_only_what_its_permissions_open(self) -> None:
        self.assertEqual(hrefs(marketing_hub_sections(marketing_sections(SHOP_DISCOUNTS_ONLY))), ["/catalog-discounts"])
        self.assertEqual(marketing_hub_sections(marketing_sections(SHOP_NOTHING)), ())

    def test_every_description_and_icon_belongs_to_a_section(self) -> None:
        import app.services.marketing_nav as nav

        keys = {value.key for value in vars(nav).values() if isinstance(value, nav.MarketingSection)}
        keys |= {section.key for section in nav._CLUB_SECTIONS}
        self.assertEqual(set(SECTION_DESCRIPTIONS), keys)
        self.assertEqual(set(SECTION_ICONS), keys)

    def test_the_sidebar_entry_opens_the_list_and_stays_active_on_a_section(self) -> None:
        viewer = viewer_from_context(OWNER, is_owner=True, marketing_sections=marketing_sections(OWNER))
        for path in (MARKETING_LIST_HREF, "/catalog-discounts"):
            items = {i.key: i for s in build_sidebar(viewer, path=path) for i in s.items}
            self.assertEqual(items["marketing"].href, MARKETING_LIST_HREF)
            self.assertTrue(items["marketing"].active, path)


class MarketingListRouteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.staff: dict | None = None
        self._spa = tempfile.TemporaryDirectory()
        spa_dir = Path(self._spa.name)
        (spa_dir / "marketing").mkdir()
        (spa_dir / "marketing" / "index.html").write_text("<html><body>marketing-shell</body></html>", encoding="utf-8")
        self._spa_patch = patch.object(spa_pages, "SPA_DIR", spa_dir)
        self._spa_patch.start()
        spa_pages._cache.clear()

        async def require_staff() -> dict:
            if self.staff is None:
                raise HTTPException(status_code=401)
            return self.staff

        app = FastAPI()
        register_marketing_pages(app, require_staff=require_staff)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://example.test")

    async def asyncTearDown(self) -> None:
        self._spa_patch.stop()
        spa_pages._cache.clear()
        self._spa.cleanup()
        await self.client.aclose()

    async def _hub_hrefs(self, staff: dict | None) -> list[str]:
        self.staff = staff
        response = await self.client.get(HUB_API_PATH)
        self.assertEqual(response.status_code, 200)
        return [row["href"] for group in response.json()["groups"] for row in group["rows"]]

    async def test_owner_gets_the_grouped_rows_with_a_solar_icon_each(self) -> None:
        self.staff = OWNER
        response = await self.client.get(HUB_API_PATH)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        groups = response.json()["groups"]
        self.assertTrue(all(group["key"] and group["label"] for group in groups))
        rows = [row for group in groups for row in group["rows"]]
        # Group messages (with the campaigns merged into them) are a sidebar entry of their own, not a list row.
        listed = [s.href for s in marketing_sections(OWNER) if s.href not in ("/broadcast", "/shop-broadcast", "/campaigns")]
        self.assertEqual(sorted(row["href"] for row in rows), sorted(listed))
        self.assertIn("/catalog-discounts", [row["href"] for row in rows])
        self.assertNotIn("/broadcast", [row["href"] for row in rows])
        for row in rows:
            self.assertTrue(row["icon"].startswith("solar:"), row)
            self.assertTrue(row["label"] and row["description"], row)

    async def test_a_shop_gets_only_its_own_sections(self) -> None:
        self.assertEqual(await self._hub_hrefs(SHOP_DISCOUNTS_ONLY), ["/catalog-discounts"])

    async def test_staff_without_any_section_is_refused_by_the_data_and_the_page(self) -> None:
        self.staff = SHOP_NOTHING
        self.assertEqual((await self.client.get(HUB_API_PATH)).status_code, 403)
        self.assertEqual((await self.client.get(MARKETING_LIST_HREF)).status_code, 403)

    async def test_a_visitor_without_a_session_is_refused(self) -> None:
        self.staff = None
        self.assertEqual((await self.client.get(HUB_API_PATH)).status_code, 401)
        self.assertEqual((await self.client.get(MARKETING_LIST_HREF)).status_code, 401)

    async def test_the_page_is_the_exported_react_shell_for_allowed_staff(self) -> None:
        for staff in (OWNER, SHOP_DISCOUNTS_ONLY):
            self.staff = staff
            page = await self.client.get(MARKETING_LIST_HREF)
            self.assertEqual(page.status_code, 200)
            self.assertIn("marketing-shell", page.text)


if __name__ == "__main__":
    unittest.main()
