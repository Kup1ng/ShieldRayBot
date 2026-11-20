"""The pack and renewal data the React plan forms read: the Owner's plans only; shops manage none."""

from __future__ import annotations

from sqlalchemy import func, select

from app.db.models import Plan, ServiceAddonPack
from app.services.panel_plan_packs import user_pack_config
from app.services.shop_scope import ShopScopeError
from tests.test_panel_catalog_api import OWNER, SHOP2, SHOP3, CatalogApiCase


class PackFormDataTests(CatalogApiCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        async with self.Session() as session:
            session.add_all(
                [
                    Plan(id=4, name="OwnerExtra", price=10, duration_days=30, allow_buy_extra=True, extra_gb_price=700, extra_month_price=9000),
                    Plan(id=5, name="OwnerBare", price=10, duration_days=30),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    ServiceAddonPack(id=10, name="v", kind="volume", amount=20, price=1, plan_id=4, button_style="danger", sort_order=1, is_general=False),
                    ServiceAddonPack(id=11, name="v", kind="volume", amount=5, price=1, plan_id=4, button_style=None, sort_order=0, is_general=False),
                    ServiceAddonPack(id=12, name="d", kind="duration", amount=90, price=1, plan_id=4, button_style="", is_general=False),
                    # Same plan id but a row a shop once owned, and another plan's row: never shown.
                    ServiceAddonPack(id=13, name="x", kind="volume", amount=77, price=1, owner_reseller_id=3, plan_id=4, is_general=False),
                    ServiceAddonPack(id=14, name="y", kind="volume", amount=66, price=1, plan_id=1, is_general=False),
                ]
            )
            await session.commit()

    async def test_the_owner_gets_the_packs_of_an_owner_plan_with_months_and_colours(self) -> None:
        body = (await self.get(OWNER, "/api/panel/plans/4")).json()
        self.assertEqual(body["packs"]["volume"], [{"amount": 5, "button_style": "inherit"}, {"amount": 20, "button_style": "danger"}])
        self.assertEqual(body["packs"]["duration"], [{"amount": 3, "button_style": ""}])
        self.assertEqual(
            {k: body["plan"][k] for k in ("allow_buy_extra", "extra_gb_price", "extra_month_price", "carry_remaining_quota")},
            {"allow_buy_extra": True, "extra_gb_price": 700, "extra_month_price": 9000, "carry_remaining_quota": True},
        )

    async def test_a_shop_cannot_read_the_packs_of_any_plan(self) -> None:
        for staff in (SHOP2, SHOP3):
            for plan_id in (2, 4):
                response = await self.get(staff, f"/api/panel/plans/{plan_id}")
                self.assertEqual(response.status_code, 403, (staff["bot_user_id"], plan_id))
                self.assertNotIn("packs", response.text)

    async def test_each_plan_keeps_its_own_stairs_and_a_plan_without_any_has_none(self) -> None:
        body = (await self.get(OWNER, "/api/panel/plans/1")).json()
        self.assertEqual(body["packs"], {"volume": [{"amount": 66, "button_style": "inherit"}], "duration": []})
        bare = (await self.get(OWNER, "/api/panel/plans/5")).json()
        self.assertEqual(bare["packs"], {"volume": [], "duration": []})

    async def test_pack_style_options_list_every_colour_with_the_default_first(self) -> None:
        body = (await self.get(OWNER, "/api/panel/plans/4")).json()
        self.assertEqual([o["value"] for o in body["pack_style_options"]], ["inherit", "", "primary", "success", "danger"])

    async def test_the_overview_carries_only_the_customer_pack_limits(self) -> None:
        owner = (await self.get(OWNER, "/api/panel/plans")).json()
        self.assertEqual(owner["pack_config"], {"user": user_pack_config()})
        self.assertEqual(owner["pack_config"]["user"]["duration"]["max"], 120)
        self.assertEqual(owner["pack_config"]["user"]["volume"]["defaults"], [1, 5, 10, 50])
        self.assertEqual([o["value"] for o in owner["pack_style_options"]], ["inherit", "", "primary", "success", "danger"])
        self.assertEqual((await self.get(SHOP2, "/api/panel/plans")).status_code, 403)


class FormContractTests(CatalogApiCase):
    """The browser posts repeated fields; the existing handlers must read them back as the editor showed them."""

    async def test_customer_stairs_are_stored_for_the_owner_and_read_back_in_months(self) -> None:
        from starlette.datastructures import FormData

        from app.services.panel_plan_packs import user_plan_packs
        from app.services.service_addons import replace_plan_scoped_packs_from_form

        form = FormData(
            [
                ("plan_vol_amount", "5"), ("plan_vol_amount", "20"), ("plan_vol_style", "inherit"), ("plan_vol_style", "danger"),
                ("plan_dur_amount", "3"), ("plan_dur_style", "inherit"),
            ]
        )
        async with self.Session() as session:
            plan = await session.get(Plan, 1)
            plan.allow_buy_extra = True
            plan.extra_gb_price = 100
            plan.extra_month_price = 1000
            await replace_plan_scoped_packs_from_form(session, OWNER, plan_id=1, form=form)
            await session.commit()
            rows = await user_plan_packs(session, plan)
            shop_row = await session.get(Plan, 3)
            self.assertEqual(await user_plan_packs(session, shop_row), {"volume": [], "duration": []})
        self.assertEqual(rows["volume"], [{"amount": 5, "button_style": "inherit"}, {"amount": 20, "button_style": "danger"}])
        self.assertEqual(rows["duration"], [{"amount": 3, "button_style": "inherit"}])

    async def test_no_shop_can_write_stairs_and_the_owner_not_onto_a_shop_row(self) -> None:
        from starlette.datastructures import FormData

        from app.services.service_addons import replace_plan_scoped_packs_from_form

        form = FormData([("plan_vol_amount", "5"), ("plan_vol_style", "inherit")])
        async with self.Session() as session:
            for staff, plan_id in ((SHOP2, 2), (SHOP2, 1), (SHOP3, 2)):
                with self.assertRaises(ShopScopeError):
                    await replace_plan_scoped_packs_from_form(session, staff, plan_id=plan_id, form=form)
            with self.assertRaises(ValueError):
                await replace_plan_scoped_packs_from_form(session, OWNER, plan_id=2, form=form)
            await session.rollback()
            count = await session.scalar(select(func.count()).select_from(ServiceAddonPack).where(ServiceAddonPack.plan_id.in_([1, 2])))
        self.assertEqual(count, 0)
