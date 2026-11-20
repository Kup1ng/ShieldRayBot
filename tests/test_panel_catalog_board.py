"""The plans JSON for the React list grouped by category, and the category choices of the plan forms."""

from __future__ import annotations

import unittest

from sqlalchemy import delete, update

from app.db.models import BotUser, Plan, PlanCategory, ResellerSetting, ServiceAddonPack, Setting
from app.services.plan_category_board import NOTE_CATEGORY_OFF, NOTE_NO_PLANS
from app.services.users import _SETTINGS_CACHE
from tests.test_panel_catalog_api import OWNER, SHOP2, SHOP3, CatalogApiCase

SHOP4 = {"role": "reseller", "permissions": ["plans"], "bot_user_id": 4}
HOSTILE = "<img src=x onerror=alert(1)>"
OWNER_PLAN_IDS = {1, 21, 22, 23, 24, 25}
OWNER_GROUPS = ["PlatformCat", HOSTILE, "خاموش", "اقتصادی"]


class BoardCase(CatalogApiCase):
    """The Owner has four categories (one switched off); shops 2, 3 and 4 keep old rows nobody manages."""

    async def _seed(self) -> None:
        await super()._seed()
        async with self.Session() as session:
            session.add(BotUser(id=4, telegram_id=104, referral_code="shop4", role="reseller"))
            await session.flush()
            session.add_all(
                [
                    PlanCategory(id=11, name="اقتصادی", owner_reseller_id=None, sort_order=5, button_style="danger"),
                    PlanCategory(id=12, name=HOSTILE, owner_reseller_id=None, sort_order=1, button_style="success"),
                    PlanCategory(id=13, name="خاموش", owner_reseller_id=None, sort_order=3, is_active=False, button_style=""),
                    PlanCategory(id=15, name="دستهٔ فروشگاه سه", owner_reseller_id=3, sort_order=0),
                    Setting(key="btn_style_shop_kind_fixed", value="success"),
                    # A shop's own colour must never reach the Owner's board.
                    ResellerSetting(reseller_user_id=2, key="btn_style_shop_kind_fixed", value="danger"),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    Plan(id=21, name="ویژه‌یک", price=1, duration_days=30, category_id=12),
                    Plan(id=22, name="اقتصادی‌یک", price=1, duration_days=30, category_id=11),
                    Plan(id=23, name="پایه", price=1, duration_days=30, category_id=1),
                    Plan(id=24, name="بی‌دسته", price=1, duration_days=30),
                    Plan(id=25, name="در دستهٔ خاموش", price=1, duration_days=30, category_id=13, is_active=False),
                    Plan(id=41, name="شاپ چهار", price=1, duration_days=30, owner_reseller_id=4),
                ]
            )
            await session.commit()


class PlanBoardJsonTests(BoardCase):
    async def _board(self, staff: dict = OWNER) -> dict:
        return (await self.get(staff, "/api/panel/plans")).json()["plan_board"]

    async def test_groups_follow_the_bots_category_order_with_the_colour_of_each_bot_button(self) -> None:
        board = await self._board()
        self.assertTrue(board["has_categories"])
        self.assertEqual([g["name"] for g in board["groups"]], OWNER_GROUPS)
        # PlatformCat inherits the «ثابت» colour, a named colour is its own, an explicit white is plain.
        self.assertEqual([g["tone"] for g in board["groups"]], ["success", "success", "default", "danger"])
        self.assertEqual([g["plan_ids"] for g in board["groups"]], [[23], [21], [25], [22]])

    async def test_a_category_says_why_it_has_no_bot_button_and_the_ends_cannot_move_further(self) -> None:
        groups = (await self._board())["groups"]
        by_name = {g["name"]: g for g in groups}
        self.assertTrue(by_name["اقتصادی"]["in_bot"])
        self.assertIsNone(by_name["اقتصادی"]["bot_note"])
        self.assertFalse(by_name["خاموش"]["in_bot"])
        self.assertEqual(by_name["خاموش"]["bot_note"], NOTE_CATEGORY_OFF)
        self.assertFalse(by_name["خاموش"]["is_active"])
        self.assertEqual([(g["can_move_up"], g["can_move_down"]) for g in groups], [(False, True), (True, True), (True, True), (True, False)])

    async def test_plans_without_a_category_sit_under_the_other_group(self) -> None:
        board = await self._board()
        self.assertEqual(sorted(board["other"]["plan_ids"]), [1, 24])
        self.assertEqual(board["other"]["title"], "سایر")

    async def test_every_plan_of_the_list_is_in_exactly_one_group(self) -> None:
        body = (await self.get(OWNER, "/api/panel/plans")).json()
        listed = [i for g in body["plan_board"]["groups"] for i in g["plan_ids"]] + body["plan_board"]["other"]["plan_ids"]
        self.assertEqual(sorted(listed), sorted(p["id"] for p in body["plans"]))

    async def test_a_category_without_plans_still_has_a_group_that_explains_itself(self) -> None:
        async with self.Session() as session:
            session.add(PlanCategory(id=16, name="خالی", owner_reseller_id=None, sort_order=9))
            await session.commit()
        group = next(g for g in (await self._board())["groups"] if g["name"] == "خالی")
        self.assertEqual((group["plan_ids"], group["bot_note"]), ([], NOTE_NO_PLANS))

    async def test_without_categories_the_owner_gets_a_flat_list(self) -> None:
        async with self.Session() as session:
            await session.execute(update(Plan).values(category_id=None))
            await session.execute(update(ServiceAddonPack).values(category_id=None))
            await session.execute(delete(PlanCategory).where(PlanCategory.owner_reseller_id.is_(None)))
            await session.commit()
        board = await self._board()
        self.assertEqual((board["has_categories"], board["groups"]), (False, []))
        self.assertEqual(set(board["other"]["plan_ids"]), OWNER_PLAN_IDS)

    async def test_a_shop_gets_no_board_and_the_owner_board_holds_no_shop_rows(self) -> None:
        for staff in (SHOP2, SHOP3, SHOP4):
            self.assertEqual((await self.get(staff, "/api/panel/plans")).status_code, 403, staff["bot_user_id"])
        board = await self._board()
        self.assertEqual([g["name"] for g in board["groups"]], OWNER_GROUPS)
        everything = {i for g in board["groups"] for i in g["plan_ids"]} | set(board["other"]["plan_ids"])
        self.assertEqual(everything, OWNER_PLAN_IDS)

    async def test_category_rows_carry_the_tone_of_their_bot_button(self) -> None:
        categories = {c["name"]: c for c in (await self.get(OWNER, "/api/panel/plans")).json()["categories"]}
        self.assertEqual((categories["اقتصادی"]["tone"], categories[HOSTILE]["tone"], categories["خاموش"]["tone"]), ("danger", "success", "default"))

    async def test_hostile_names_travel_as_data_for_the_screen_to_escape(self) -> None:
        board = await self._board()
        self.assertIn(HOSTILE, [g["name"] for g in board["groups"]])


class PlanFormCategoriesTests(BoardCase):
    """The category chips of the plan forms: which categories a plan may be put in."""

    async def _offered(self, plan_id: int) -> dict[str, dict]:
        body = (await self.get(OWNER, f"/api/panel/plans/{plan_id}")).json()
        return {c["name"]: c for c in body["categories"]}

    async def test_only_switched_on_user_categories_are_offered_with_their_colour(self) -> None:
        offered = await self._offered(24)
        self.assertEqual(set(offered), {"PlatformCat", HOSTILE, "اقتصادی"})
        self.assertEqual((offered[HOSTILE]["tone"], offered["اقتصادی"]["tone"]), ("success", "danger"))
        self.assertTrue(all(c["is_active"] for c in offered.values()))

    async def test_the_plans_own_switched_off_category_stays_on_offer(self) -> None:
        offered = await self._offered(25)
        self.assertIn("خاموش", offered)
        self.assertFalse(offered["خاموش"]["is_active"])
        plan = (await self.get(OWNER, "/api/panel/plans/25")).json()["plan"]
        self.assertEqual(plan["category_id"], 13)

    async def test_shop_categories_are_never_offered_and_shops_get_no_form(self) -> None:
        offered = await self._offered(24)
        self.assertNotIn("Shop2Cat", offered)
        self.assertNotIn("دستهٔ فروشگاه سه", offered)
        self.assertEqual((await self.get(SHOP3, "/api/panel/plans/3")).status_code, 403)
        self.assertEqual((await self.get(SHOP4, "/api/panel/plans/41")).status_code, 403)
        self.assertEqual((await self.get(OWNER, "/api/panel/plans/41")).status_code, 404)

    async def test_the_colours_a_new_category_can_take_are_part_of_the_answer(self) -> None:
        body = (await self.get(OWNER, "/api/panel/plans/24")).json()
        values = [option["value"] for option in body["category_style_options"]]
        self.assertIn("inherit", values)
        self.assertEqual(set(body["category_style_options"][0]), {"value", "label", "tone"})


class NamingDefaultsTests(BoardCase):
    """The preview of the plan forms starts from the global naming: an empty saved prefix means no prefix."""

    async def test_a_prefix_that_was_never_stored_is_the_built_in_default(self) -> None:
        body = (await self.get(OWNER, "/api/panel/plans")).json()
        self.assertEqual(body["naming_defaults"]["prefix"], "clk")

    async def test_a_prefix_saved_empty_stays_empty_in_the_overview_and_the_edit_form(self) -> None:
        async with self.Session() as session:
            session.add(Setting(key="pg_username_prefix", value=""))
            await session.commit()
        _SETTINGS_CACHE.clear()
        overview = (await self.get(OWNER, "/api/panel/plans")).json()
        edit = (await self.get(OWNER, "/api/panel/plans/1")).json()
        self.assertEqual(overview["naming_defaults"]["prefix"], "")
        self.assertEqual(edit["naming_defaults"]["prefix"], "")

    async def test_a_shops_own_empty_prefix_does_not_leak_into_the_owner_forms(self) -> None:
        async with self.Session() as session:
            session.add(ResellerSetting(reseller_user_id=2, key="pg_username_prefix", value=""))
            await session.commit()
        _SETTINGS_CACHE.clear()
        self.assertEqual((await self.get(OWNER, "/api/panel/plans")).json()["naming_defaults"]["prefix"], "clk")
        self.assertEqual((await self.get(OWNER, "/api/panel/plans/1")).json()["naming_defaults"]["prefix"], "clk")


if __name__ == "__main__":
    unittest.main()
