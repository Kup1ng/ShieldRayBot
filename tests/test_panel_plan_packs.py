"""The pack and renewal data the React plan forms read: scoped to the viewer's own plans."""

from __future__ import annotations

from app.db.models import Plan, ServiceAddonPack
from app.services.panel_plan_packs import user_pack_config
from tests.test_panel_catalog_api import OWNER, SHOP2, SHOP3, CatalogApiCase


class PackFormDataTests(CatalogApiCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        async with self.Session() as session:
            session.add_all(
                [
                    Plan(id=4, name="Shop2Extra", price=10, duration_days=30, owner_reseller_id=2, allow_buy_extra=True, extra_gb_price=700, extra_month_price=9000),
                    ServiceAddonPack(id=10, name="v", kind="volume", amount=20, price=1, owner_reseller_id=2, plan_id=4, button_style="danger", sort_order=1, is_general=False),
                    ServiceAddonPack(id=11, name="v", kind="volume", amount=5, price=1, owner_reseller_id=2, plan_id=4, button_style=None, sort_order=0, is_general=False),
                    ServiceAddonPack(id=12, name="d", kind="duration", amount=90, price=1, owner_reseller_id=2, plan_id=4, button_style="", is_general=False),
                    # Same plan id but another shop's row, and another plan's row: never shown.
                    ServiceAddonPack(id=13, name="x", kind="volume", amount=77, price=1, owner_reseller_id=3, plan_id=4, is_general=False),
                    ServiceAddonPack(id=14, name="y", kind="volume", amount=66, price=1, owner_reseller_id=2, plan_id=2, is_general=False),
                ]
            )
            await session.commit()

    async def test_a_shop_gets_the_packs_of_its_own_plan_with_months_and_colours(self) -> None:
        body = (await self.get(SHOP2, "/api/panel/plans/4")).json()
        self.assertEqual(body["packs"]["volume"], [{"amount": 5, "button_style": "inherit"}, {"amount": 20, "button_style": "danger"}])
        self.assertEqual(body["packs"]["duration"], [{"amount": 3, "button_style": ""}])
        self.assertEqual(
            {k: body["plan"][k] for k in ("allow_buy_extra", "extra_gb_price", "extra_month_price", "carry_remaining_quota")},
            {"allow_buy_extra": True, "extra_gb_price": 700, "extra_month_price": 9000, "carry_remaining_quota": True},
        )

    async def test_another_shop_cannot_read_the_packs_of_the_plan(self) -> None:
        self.assertEqual((await self.get(SHOP3, "/api/panel/plans/4")).status_code, 404)
        self.assertEqual((await self.get(OWNER, "/api/panel/plans/4")).status_code, 404)

    async def test_each_plan_keeps_its_own_stairs_and_a_plan_without_any_has_none(self) -> None:
        body = (await self.get(SHOP2, "/api/panel/plans/2")).json()
        self.assertEqual(body["packs"], {"volume": [{"amount": 66, "button_style": "inherit"}], "duration": []})
        other = (await self.get(SHOP3, "/api/panel/plans/3")).json()
        self.assertEqual(other["packs"], {"volume": [], "duration": []})

    async def test_pack_style_options_list_every_colour_with_the_default_first(self) -> None:
        body = (await self.get(SHOP2, "/api/panel/plans/4")).json()
        self.assertEqual([o["value"] for o in body["pack_style_options"]], ["inherit", "", "primary", "success", "danger"])

    async def test_the_overview_carries_only_the_customer_pack_limits(self) -> None:
        shop = (await self.get(SHOP2, "/api/panel/plans")).json()
        self.assertEqual(shop["pack_config"], {"user": user_pack_config()})
        self.assertEqual(shop["pack_config"]["user"]["duration"]["max"], 120)
        self.assertEqual(shop["pack_config"]["user"]["volume"]["defaults"], [1, 5, 10, 50])
        owner = (await self.get(OWNER, "/api/panel/plans")).json()
        self.assertEqual(owner["pack_config"], {"user": user_pack_config()})
        self.assertEqual([o["value"] for o in owner["pack_style_options"]], ["inherit", "", "primary", "success", "danger"])


class FormContractTests(CatalogApiCase):
    """The browser posts repeated fields; the existing handlers must read them back as the editor showed them."""

    async def test_customer_stairs_are_stored_for_the_shop_and_read_back_in_months(self) -> None:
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
            plan = await session.get(Plan, 2)
            plan.allow_buy_extra = True
            plan.extra_gb_price = 100
            plan.extra_month_price = 1000
            await replace_plan_scoped_packs_from_form(session, SHOP2, plan_id=2, form=form)
            await session.commit()
            rows = await user_plan_packs(session, plan)
            other_shop = await session.get(Plan, 3)
            self.assertEqual(await user_plan_packs(session, other_shop), {"volume": [], "duration": []})
        self.assertEqual(rows["volume"], [{"amount": 5, "button_style": "inherit"}, {"amount": 20, "button_style": "danger"}])
        self.assertEqual(rows["duration"], [{"amount": 3, "button_style": "inherit"}])

    async def test_another_shop_cannot_write_stairs_onto_a_plan_it_does_not_own(self) -> None:
        from starlette.datastructures import FormData

        from app.services.service_addons import replace_plan_scoped_packs_from_form

        form = FormData([("plan_vol_amount", "5"), ("plan_vol_style", "inherit")])
        async with self.Session() as session:
            with self.assertRaises(ValueError):
                await replace_plan_scoped_packs_from_form(session, SHOP3, plan_id=2, form=form)
