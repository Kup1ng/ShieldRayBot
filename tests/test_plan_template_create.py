"""«ساخت تمپلیت» on a new plan: the owner's plan is saved with the template the panel just made.

ShieldRay has one PasarGuard panel and only the owner creates plans, so the template is made with the
platform's panel client.
"""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Plan
from tests.test_update_owner_only import OWNER_SESSION, RoutesHarness

FORM = {
    "name": "Gold",
    "price": "150000",
    "duration_days": "30",
    "data_limit_gb": "50",
    "mode": "custom",
    "group_1": "3",
    "also_create_template": "1",
}


class PlanTemplateCreateTests(RoutesHarness):
    async def post_plan(self, panel: MagicMock) -> object:
        cookie = f"session={self.signer.dumps(OWNER_SESSION)}; csrf=token"
        headers = {"cookie": cookie, "x-csrf-token": "token", "origin": "http://panel.test"}
        with (
            patch("app.services.pasarguard.get_pg", return_value=panel),
            patch("app.services.pg_quota.assert_user_plan_within_limits", AsyncMock()),
            patch("app.services.plans_catalog.staff_can_create_pg_template", return_value=True),
            patch("app.services.plans_catalog.plan_groups_denial", return_value=None),
        ):
            return await self.client.post("/plans", data={**FORM, "csrf_token": "token"}, headers=headers)

    async def saved_plans(self) -> list[Plan]:
        async with async_sessionmaker(self.engine)() as session:
            return list(await session.scalars(select(Plan)))

    async def test_the_template_is_made_on_the_panel_and_kept_on_the_plan(self) -> None:
        panel = MagicMock()
        panel.create_user_template = AsyncMock(return_value={"id": 77})

        response = await self.post_plan(panel)

        self.assertEqual(response.status_code, 303, response.text)
        self.assertNotIn("err=", response.headers["location"])
        payload = panel.create_user_template.await_args.args[0]
        self.assertEqual((payload["name"], payload["group_ids"]), ("Gold", [3]))
        [plan] = await self.saved_plans()
        self.assertEqual(plan.pg_template_id, 77)

    async def test_a_panel_refusal_saves_no_plan_and_says_why(self) -> None:
        panel = MagicMock()
        panel.create_user_template = AsyncMock(side_effect=RuntimeError("panel down"))

        response = await self.post_plan(panel)

        self.assertEqual(response.status_code, 303)
        self.assertIn("err=", response.headers["location"])
        self.assertEqual(await self.saved_plans(), [])


if __name__ == "__main__":
    unittest.main()
