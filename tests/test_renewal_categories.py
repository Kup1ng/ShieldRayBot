"""Renewal offers the plans of the service's own type, the current one first; a service of unknown type is grouped by category."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from sqlalchemy import select

from app.bot.panel_history import panel_history
from app.db.models import BotUser, Plan, PlanCategory, UserService
from app.services.service_renewals import RENEWAL_UNAVAILABLE, renewal_choices
from tests.chat_sim import ChatSim

BACK = "بازگشت"


def _plan(plan_id: int, category_id: int | None, *, gb: float = 50, days: int = 30) -> SimpleNamespace:
    return SimpleNamespace(id=plan_id, category_id=category_id, data_limit_gb=gb, duration_days=days)


class ChoicesTests(unittest.TestCase):
    def test_a_known_plan_keeps_only_its_type_with_the_current_plan_first(self) -> None:
        plans = [_plan(1, 10), _plan(2, 10, gb=100), _plan(3, None), _plan(4, 11)]
        categories = [SimpleNamespace(id=10), SimpleNamespace(id=11)]
        choices = renewal_choices(plans, categories, service_plan=_plan(2, 10, gb=100))
        self.assertEqual(choices.current.id, 2)
        self.assertEqual([p.id for p in choices.options], [2, 1])
        self.assertEqual(choices.categories, [])

    def test_an_uncategorized_plan_matches_only_uncategorized_plans(self) -> None:
        plans = [_plan(1, 10), _plan(3, None), _plan(5, None, gb=10)]
        choices = renewal_choices(plans, [SimpleNamespace(id=10)], service_plan=_plan(3, None))
        self.assertEqual([p.id for p in choices.options], [3, 5])

    def test_a_retired_plan_has_no_current_button_but_still_sets_the_type(self) -> None:
        choices = renewal_choices([_plan(1, 10), _plan(2, 11)], [SimpleNamespace(id=10)], service_plan=_plan(99, 10))
        self.assertIsNone(choices.current)
        self.assertEqual([p.id for p in choices.options], [1])

    def test_without_a_known_plan_every_plan_is_grouped_by_category(self) -> None:
        plans = [_plan(1, 10), _plan(2, 10, gb=100), _plan(3, None)]
        categories = [SimpleNamespace(id=10), SimpleNamespace(id=11)]
        choices = renewal_choices(plans, categories, service_plan=None)
        self.assertIsNone(choices.current)
        self.assertEqual([p.id for p in choices.options], [1, 2, 3])
        self.assertEqual([c.id for c in choices.categories], [10])
        self.assertEqual([p.id for p in choices.in_category(10)], [1, 2])
        self.assertEqual([p.id for p in choices.uncategorized], [3])
        self.assertIsNone(choices.category(11))


class _RenewalFlow(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        panel_history.clear()
        self.addCleanup(panel_history.clear)
        patcher = patch("app.bot.middlewares._rate_limited", MagicMock(return_value=False))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.sim = ChatSim(5901)
        await self.sim.start(owner=False)
        self.addAsyncCleanup(self.sim.stop)
        await self.sim.type("/start")
        async with self.sim.Session() as session:
            me = await session.scalar(select(BotUser).where(BotUser.telegram_id == 5901))
            session.add_all([
                BotUser(id=951, telegram_id=9510, referral_code="other951"),
                PlanCategory(id=10, name="اقتصادی", audience="users"),
                PlanCategory(id=11, name="ویژه", audience="users"),
                PlanCategory(id=12, name="خالی", audience="users"),
            ])
            # Plans reference their categories by foreign key, so the categories go in first.
            await session.flush()
            session.add_all([
                Plan(id=1, name="ماهانه ۵۰", price=100, data_limit_gb=50, duration_days=30, category_id=10, is_active=True),
                Plan(id=2, name="ماهانه ۲۰", price=80, data_limit_gb=20, duration_days=30, category_id=10, is_active=True),
                Plan(id=3, name="سه‌ماهه", price=300, data_limit_gb=200, duration_days=90, category_id=11, is_active=True),
                Plan(id=4, name="بدون دسته", price=90, data_limit_gb=40, duration_days=30, is_active=True),
            ])
            await session.flush()
            session.add_all([
                UserService(id=70, bot_user_id=me.id, plan_id=1, pg_user_id=70, pg_username="me70"),
                UserService(id=71, bot_user_id=951, plan_id=1, pg_user_id=71, pg_username="other71"),
                UserService(id=72, bot_user_id=me.id, plan_id=None, pg_user_id=72, pg_username="me72"),
                UserService(id=73, bot_user_id=me.id, plan_id=4, pg_user_id=73, pg_username="me73"),
            ])
            await session.commit()
        self.panel = [m for m in self.sim.telegram.visible() if m.from_bot][-1]

    async def tap(self, data: str) -> None:
        await self.sim._tap(self.sim.telegram.messages[self.panel.message_id], data)

    def buttons(self) -> list[tuple[str, str]]:
        return [b for row in self.sim.telegram.messages[self.panel.message_id].inline for b in row]


class SameTypeRenewalTests(_RenewalFlow):
    async def test_only_plans_of_the_services_type_are_listed_current_first(self) -> None:
        await self.tap("svc:renew:70")

        texts = [t for t, _ in self.buttons()]
        self.assertTrue(texts[0].startswith("🔄 پلن فعلی · ماهانه ۵۰"), texts)
        self.assertTrue(texts[1].startswith("⬇️ تنزل · ماهانه ۲۰"), texts)
        self.assertEqual(
            [d for _, d in self.buttons() if d.startswith("svc:renew")], ["svc:renewpay:70:1", "svc:renewpay:70:2"]
        )
        self.assertNotIn("سه‌ماهه", " ".join(texts))
        self.assertNotIn("بدون دسته", " ".join(texts))

    async def test_an_uncategorized_service_lists_only_uncategorized_plans(self) -> None:
        await self.tap("svc:renew:73")
        self.assertEqual([d for _, d in self.buttons() if d.startswith("svc:renew")], ["svc:renewpay:73:4"])

    async def test_a_stale_category_button_does_not_open_plans_of_another_type(self) -> None:
        await self.tap("svc:renew:70")
        before = self.buttons()
        for data in ("svc:renewcat:70:11", "svc:renewcat:70:none"):
            with self.subTest(data=data):
                await self.tap(data)
                self.assertEqual(self.buttons(), before)
        self.assertTrue(self.sim.telegram.alerts)

    async def test_a_crafted_pay_button_of_another_type_is_refused_before_any_preview(self) -> None:
        await self.tap("svc:renew:70")
        before = self.buttons()
        await self.tap("svc:renewpay:70:3")
        self.assertEqual(self.buttons(), before)
        self.assertTrue(any("همین نوع" in alert for alert in self.sim.telegram.alerts), self.sim.telegram.alerts)

    async def test_another_customers_service_does_not_open(self) -> None:
        await self.tap("svc:renew:70")
        before = self.buttons()
        await self.tap("svc:renew:71")
        self.assertEqual(self.buttons(), before)
        self.assertTrue(self.sim.telegram.alerts)

    async def test_an_empty_own_category_tells_the_customer_to_buy_a_new_service(self) -> None:
        async with self.sim.Session() as session:
            for plan_id in (1, 2):
                (await session.get(Plan, plan_id)).is_active = False
            await session.commit()
        await self.tap("svc:renew:70")
        self.assertEqual(self.sim.telegram.alerts[-1], RENEWAL_UNAVAILABLE)
        self.assertNotIn("svc:renewpay:", " ".join(d for _, d in self.buttons()))


class UnknownTypeRenewalTests(_RenewalFlow):
    """Service 72 has no known plan, so nothing limits its renewal to a type: the shop-like grouping stays."""

    async def test_the_categories_come_first_without_a_current_plan(self) -> None:
        await self.tap("svc:renew:72")

        texts = [t for t, _ in self.buttons()]
        self.assertEqual(
            [d for _, d in self.buttons()[:3]], ["svc:renewcat:72:10", "svc:renewcat:72:11", "svc:renewcat:72:none"]
        )
        self.assertEqual(texts[:3], ["اقتصادی", "ویژه", "سایر"])
        self.assertNotIn("خالی", texts)

    async def test_a_category_lists_its_plans_and_back_returns(self) -> None:
        await self.tap("svc:renew:72")
        await self.tap("svc:renewcat:72:10")

        self.assertEqual(
            [d for _, d in self.buttons() if d.startswith("svc:renewpay:")], ["svc:renewpay:72:1", "svc:renewpay:72:2"]
        )
        self.assertEqual([d for t, d in self.buttons() if BACK in t], ["svc:renew:72"])
        await self.tap("svc:renew:72")
        self.assertEqual(self.buttons()[0][1], "svc:renewcat:72:10")

    async def test_plans_without_a_category_are_under_other(self) -> None:
        await self.tap("svc:renew:72")
        await self.tap("svc:renewcat:72:none")
        self.assertEqual([d for _, d in self.buttons() if d.startswith("svc:renewpay:")], ["svc:renewpay:72:4"])

    async def test_an_empty_or_unknown_category_does_not_open(self) -> None:
        await self.tap("svc:renew:72")
        before = self.buttons()
        for data in ("svc:renewcat:72:12", "svc:renewcat:72:999"):
            with self.subTest(data=data):
                await self.tap(data)
                self.assertEqual(self.buttons(), before)
        self.assertTrue(self.sim.telegram.alerts)


class UngroupedUnknownTypeRenewalTests(_RenewalFlow):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        async with self.sim.Session() as session:
            for plan in (await session.scalars(select(Plan))).all():
                plan.category_id = None
            await session.commit()

    async def test_without_categories_every_plan_is_listed(self) -> None:
        await self.tap("svc:renew:72")
        data = [d for _, d in self.buttons() if d.startswith("svc:renew")]
        self.assertEqual(sorted(data), [f"svc:renewpay:72:{n}" for n in (1, 2, 3, 4)])


if __name__ == "__main__":
    unittest.main()
