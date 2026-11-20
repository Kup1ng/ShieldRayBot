"""Only the Owner manages categories and add-on packs from the bot; a shop bot gets no catalog access."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from app.bot.handlers import plan_catalog_manage as pcm

OWNER_STAFF = {"role": "admin", "reseller_id": None, "is_platform_admin": True}


class CatalogStaffScopeTests(unittest.IsolatedAsyncioTestCase):
    async def test_shop_bot_gets_no_catalog_staff_even_for_its_owner(self) -> None:
        enriched = AsyncMock(return_value=OWNER_STAFF)
        with patch.object(pcm, "owner_enriched_staff", enriched):
            staff = await pcm.resolve_catalog_staff(MagicMock(), MagicMock(), is_reseller_bot=True)
        self.assertIsNone(staff)
        enriched.assert_not_awaited()

    async def test_owner_in_the_main_bot_gets_catalog_staff(self) -> None:
        with (
            patch.object(pcm, "owner_enriched_staff", AsyncMock(return_value=OWNER_STAFF)),
            patch.object(pcm, "staff_is_platform_admin", return_value=True),
        ):
            staff = await pcm.resolve_catalog_staff(MagicMock(), MagicMock())
        self.assertEqual(staff, OWNER_STAFF)

    async def test_non_owner_staff_in_the_main_bot_is_refused(self) -> None:
        with (
            patch.object(pcm, "owner_enriched_staff", AsyncMock(return_value={"role": "reseller", "reseller_id": 5})),
            patch.object(pcm, "staff_is_platform_admin", return_value=False),
        ):
            self.assertIsNone(await pcm.resolve_catalog_staff(MagicMock(), MagicMock()))

    async def test_shop_bot_category_screen_is_refused(self) -> None:
        message = MagicMock(answer=AsyncMock())
        state = AsyncMock()
        with patch("app.services.plan_categories.list_categories", AsyncMock()) as listed:
            await pcm.open_categories_manage(message, MagicMock(), MagicMock(), state, is_reseller_bot=True)
        listed.assert_not_awaited()
        message.answer.assert_awaited_once()

    async def test_back_in_a_shop_bot_opens_no_plans_hub(self) -> None:
        callback = MagicMock(answer=AsyncMock(), message=MagicMock())
        with patch("app.bot.handlers.reply_nav.open_admin_plans_hub", AsyncMock()) as hub:
            await pcm.pcm_back(callback, MagicMock(), MagicMock(), AsyncMock(), is_reseller_bot=True)
        hub.assert_not_awaited()
        callback.answer.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
