"""Reseller apply in the bot: the packages, their detail and the way back."""

from __future__ import annotations

import asyncio
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1]


def _package(plan_id: int, *, name: str = "پایه", category_id: int | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        id=plan_id,
        name=name,
        description="پلن ثابت",
        price=10_000,
        plan_kind="subscription",
        pg_group_ids="1,2",
        pg_role_id=3,
        allow_buy_extra=False,
        carry_remaining_period=True,
        keep_extras_on_renew=True,
        category_id=category_id,
        button_style=None,
    )


class ApplyDetailTests(unittest.TestCase):
    def test_package_detail_shows_entry_price_and_groups_without_a_usage_rate(self):
        from app.services.resellers import format_reseller_plan_apply_detail

        body = format_reseller_plan_apply_detail(_package(4, name="<b>pkg</b>"), currency="تومان")
        self.assertIn("قیمت ورود", body)
        self.assertIn("گروه‌های پاسارگارد", body)
        self.assertIn("1,2", body)
        self.assertNotIn("<b>pkg</b>", body)
        self.assertNotIn("کمیسیون", body)
        self.assertNotIn("نرخ مصرف", body)
        self.assertNotIn("PAYG", body)


class BotApplyFlowTests(unittest.TestCase):
    def test_apply_callbacks(self):
        src = (ROOT / "app/bot/handlers/reseller.py").read_text(encoding="utf-8")
        self.assertIn('F.data == "resapply:home"', src)
        self.assertNotIn("resapply:mode:", src)
        self.assertIn("format_reseller_plan_apply_detail", src)
        # Paid path must inject FSMContext
        buy = src[src.find("async def resapply_buy") : src.find("async def resapply_buy") + 800]
        self.assertIn("state: FSMContext", buy)

    def _home(self, plans: list, categories: list) -> list[str]:
        from app.bot.handlers import reseller

        async def _run():
            with (
                patch.object(reseller, "list_active_reseller_plans", AsyncMock(return_value=plans)),
                patch(
                    "app.services.plan_categories.reseller_categories_for_menu",
                    AsyncMock(return_value=categories),
                ),
            ):
                return await reseller._resapply_home_keyboard(AsyncMock(), {})

        markup = asyncio.run(_run())
        return [b.callback_data for row in markup.inline_keyboard for b in row]

    def test_apply_home_lists_the_packages_when_there_are_no_categories(self):
        callbacks = self._home([_package(4), _package(5, name="ویژه")], [])
        self.assertEqual(callbacks, ["resapply:plan:4", "resapply:plan:5", "menu:home"])

    def test_apply_home_shows_categories_when_there_are_some(self):
        category = SimpleNamespace(id=9, name="طلایی", button_style=None, icon_custom_emoji_id=None)
        callbacks = self._home([_package(4, category_id=9)], [category])
        self.assertIn("resapply:cat:9", callbacks)
        self.assertFalse(any(c.startswith("resapply:plan:") for c in callbacks))

    def test_back_from_a_package_returns_to_its_category_or_the_apply_home(self):
        from app.bot.handlers.reseller import _resapply_list_back_for_plan

        self.assertEqual(_resapply_list_back_for_plan(_package(4, category_id=3)), "resapply:cat:3")
        self.assertEqual(_resapply_list_back_for_plan(_package(4)), "resapply:home")


class WebSplitTests(unittest.TestCase):
    def test_plans_page_has_the_reseller_subscription_section(self):
        html = (ROOT / "app/web/templates/plans.html").read_text(encoding="utf-8")
        self.assertIn('id="reseller-plans-fixed"', html)
        self.assertIn("اشتراک ثابت", html)
        self.assertNotIn("ثابت (کمیسیون)", html)
        self.assertIn("fixed_reseller_plans", html)

    def test_kind_labels_have_no_commission(self):
        html = (ROOT / "app/web/templates/plans.html").read_text(encoding="utf-8")
        self.assertIn("اشتراک ثابت", html)
        self.assertNotIn("reseller-commission-field", html)
        self.assertNotIn("commission_percent", html)


class VersionTests(unittest.TestCase):
    def test_version(self):
        from app.version import __version__
        from app.services.updates import is_same_or_newer

        self.assertTrue(is_same_or_newer(__version__, "0.1.0"))
        self.assertEqual((ROOT / "VERSION").read_text(encoding="utf-8").strip(), __version__)


if __name__ == "__main__":
    unittest.main()
