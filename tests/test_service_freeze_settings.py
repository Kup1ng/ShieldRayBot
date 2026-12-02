"""The «توقف موقت» settings section: each side keeps its own copy, plans stay in the shop's scope, numbers in range."""

from __future__ import annotations

from sqlalchemy import select

from app.db.models import Plan, ResellerPlanTerm, ResellerProfile
from tests.settings_json import settings_fields, settings_url
from tests.test_service_import_settings_tab import TabHarness
from tests.test_update_owner_only import OWNER_SESSION, SHOP_SESSION

SHOP = 5
SHOP_PAGE = "/shop-settings?tab=service_actions"
SHOP_API = "/api/panel/shop-settings?tab=service_actions"


class FreezeSettingsTests(TabHarness):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        async with self._session_factory()() as session:
            # The Owner sells plans 71 and 72; the shop's scope is only 72.
            session.add_all([
                Plan(id=71, name="پلن پلتفرم", price=1),
                Plan(id=72, name="پلن شاپ", price=1),
                Plan(id=73, name="تست", price=0, is_trial=True),
            ])
            found = await session.scalar(select(ResellerProfile).where(ResellerProfile.user_id == SHOP))
            profile = found or ResellerProfile(user_id=SHOP)
            profile.plan_scope = "selected"
            session.add(profile)
            await session.flush()
            session.add(ResellerPlanTerm(reseller_id=SHOP, plan_id=72, owner_selected=True))
            await session.commit()

    def shop_fields(self, body: dict) -> dict[str, dict]:
        return {field["key"]: field for section in body["sections"] for field in section["fields"]}

    async def test_each_side_lists_only_the_plans_it_sells(self) -> None:
        owner = settings_fields((await self.call(OWNER_SESSION, "GET", settings_url("service_actions"))).json())
        shop = self.shop_fields((await self.call(SHOP_SESSION, "GET", SHOP_API)).json())
        self.assertEqual(owner["service_freeze_plans"]["kind"], "plans")
        self.assertEqual([o["value"] for o in owner["service_freeze_plans"]["options"]], ["71", "72"])
        self.assertEqual([o["value"] for o in shop["service_freeze_plans"]["options"]], ["72"])
        self.assertEqual((owner["service_freeze_enabled"]["value"], shop["service_freeze_enabled"]["value"]), (False, False))

    async def test_a_shop_saves_its_own_copy_and_keeps_only_its_plans(self) -> None:
        response = await self.form(SHOP_SESSION, SHOP_PAGE, {
            "s_service_freeze_enabled": "1", "s_service_freeze_plans": "72,71,73",
            "s_service_freeze_max_days": "7", "s_service_freeze_per_period": "2", "s_service_freeze_min_days_left": "1",
        })
        self.assertIn(response.status_code, (200, 303))
        shop, owner = await self.stored(SHOP), await self.stored(None)
        self.assertEqual((shop["service_freeze_enabled"], shop["service_freeze_plans"], shop["service_freeze_max_days"]),
                         ("1", "72", "7"))
        self.assertEqual((owner["service_freeze_enabled"], owner["service_freeze_plans"]), ("0", ""))

    async def test_the_transfer_settings_share_the_section_and_the_shops_plans(self) -> None:
        shop = self.shop_fields((await self.call(SHOP_SESSION, "GET", SHOP_API)).json())
        self.assertEqual([o["value"] for o in shop["service_transfer_plans"]["options"]], ["72"])
        await self.form(SHOP_SESSION, SHOP_PAGE, {
            "s_service_transfer_enabled": "1", "s_service_transfer_plans": "71,72",
            "s_service_transfer_link_hours": "1000", "s_service_transfer_per_period": "2",
        })
        stored = await self.stored(SHOP)
        self.assertEqual((stored["service_transfer_enabled"], stored["service_transfer_plans"]), ("1", "72"))
        self.assertEqual(stored["service_transfer_link_hours"], "168")

    async def test_all_plans_and_out_of_range_numbers(self) -> None:
        await self.form(SHOP_SESSION, SHOP_PAGE, {
            "s_service_freeze_enabled": "1", "s_service_freeze_plans": "all",
            "s_service_freeze_max_days": "900", "s_service_freeze_per_period": "-3", "s_service_freeze_min_days_left": "abc",
        })
        shop = await self.stored(SHOP)
        self.assertEqual(shop["service_freeze_plans"], "all")
        self.assertEqual((shop["service_freeze_max_days"], shop["service_freeze_per_period"]), ("90", "1"))
        self.assertEqual(shop["service_freeze_min_days_left"], "1", "a value that is not a number keeps the saved one")
