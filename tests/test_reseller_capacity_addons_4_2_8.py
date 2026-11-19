"""Reseller capacity add-ons: buy-extra switch, whitelisted amounts, renew price and schema."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.services.reseller_capacity import (
    ALLOWED_EXTRA_GB,
    ALLOWED_EXTRA_USERS,
    plan_allows_buy_extra,
    plan_extra_gb_price,
    plan_renew_price,
)
from tests.template_source import template_with_includes


class BuyExtraAmountTests(unittest.TestCase):
    def test_buy_extra_gb_rejects_forged_amount(self):
        from app.services.reseller_capacity import unit_offer

        plan = MagicMock(
            id=None,
            allow_buy_extra=True,
            plan_kind="subscription",
            extra_gb_price=1000,
        )
        profile = MagicMock(pg_admin_username="r1")
        with self.assertRaises(ValueError):
            unit_offer(profile, plan, "gb", 999_999)


class ResellerCapacityPlanTests(unittest.TestCase):
    def test_allowed_quantities_whitelist(self):
        self.assertEqual(ALLOWED_EXTRA_GB, frozenset({1, 5, 10, 50}))
        self.assertEqual(ALLOWED_EXTRA_USERS, frozenset({1, 5, 10, 20}))
        self.assertNotIn(999_999, ALLOWED_EXTRA_GB)
        self.assertNotIn(999_999, ALLOWED_EXTRA_USERS)

    def test_allow_flag(self):
        plan = MagicMock(
            allow_buy_extra=True,
            plan_kind="subscription",
            extra_gb_price=1500,
            renew_price=0,
            price=50_000,
        )
        self.assertTrue(plan_allows_buy_extra(plan))
        self.assertEqual(plan_extra_gb_price(plan), 1500)
        self.assertEqual(plan_renew_price(plan), 50_000)

    def test_renew_price_override(self):
        plan = MagicMock(renew_price=12_000, price=50_000)
        self.assertEqual(plan_renew_price(plan), 12_000)

    def test_templates_have_extra_switch(self):
        plans = template_with_includes("plans.html")
        edit = Path("app/web/templates/reseller_plan_edit.html").read_text(encoding="utf-8")
        self.assertIn("allow_buy_extra", plans)
        self.assertIn("extra_gb_price", plans)
        self.assertIn("allow_buy_extra", edit)
        self.assertIn("extra_user_price", edit)

    def test_keyboard_capacity_entries(self):
        from app.bot.keyboards import _reseller_submenu_entries

        plan_on = MagicMock(
            allow_buy_extra=True,
            plan_kind="subscription",
        )
        profile = MagicMock(plan=plan_on)
        with patch("app.services.authz.shop_feature_allowed", return_value=True):
            labels = [t for _, t in _reseller_submenu_entries(profile)]
        # Unit buy-extra + catalog packs share one hub button.
        self.assertIn("📦 بسته‌های حجم/کاربر", labels)
        self.assertNotIn("📦 خرید حجم اضافه", labels)
        self.assertNotIn("👤 خرید کاربر اضافه", labels)
        self.assertIn("🔄 تمدید سرویس", labels)

        plan_off = MagicMock(
            allow_buy_extra=False,
            plan_kind="subscription",
        )
        profile.plan = plan_off
        with patch("app.services.authz.shop_feature_allowed", return_value=True):
            labels2 = [t for _, t in _reseller_submenu_entries(profile)]
        self.assertNotIn("📦 خرید حجم اضافه", labels2)
        self.assertIn("📦 بسته‌های حجم/کاربر", labels2)
        self.assertIn("🔄 تمدید سرویس", labels2)


class SchemaAddonTests(unittest.TestCase):
    def test_model_fields(self):
        from app.db.models import ResellerPlan

        self.assertTrue(hasattr(ResellerPlan, "allow_buy_extra"))
        self.assertTrue(hasattr(ResellerPlan, "extra_gb_price"))

    def test_upgrade_adds_the_addon_columns(self):
        from sqlalchemy import inspect

        from app.db.alembic_runner import upgrade_head
        from tests.pgtest import ensure_schema, new_schema, pg_sync_engine, sync_url

        schema = ensure_schema(new_schema())
        upgrade_head(sync_url(schema))
        engine = pg_sync_engine(schema=schema)
        try:
            inspector = inspect(engine)
            plan_columns = {column["name"] for column in inspector.get_columns("reseller_plans")}
        finally:
            engine.dispose()
        self.assertLessEqual({"allow_buy_extra", "extra_gb_price"}, plan_columns)


if __name__ == "__main__":
    unittest.main()
