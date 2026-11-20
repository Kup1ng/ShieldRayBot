"""Panel quota guards and who owns the panel users a shop delivers.

Platform panel staff are held to their PasarGuard role: a staff session without a linked panel
admin fails closed. A shop has no panel admin of its own: its deliveries are created by the
main admin and stay with it (no ownership transfer), and its staff are not quota-checked.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.db.models import OrderStatus
from app.services.pg_quota import PgQuotaError, assert_can_create_user


class FailClosedWithoutPgLinkTests(unittest.IsolatedAsyncioTestCase):
    async def test_shop_staff_are_not_held_to_a_panel_role(self):
        loader = AsyncMock(side_effect=AssertionError("a shop has no panel admin to load"))
        with patch("app.services.pg_quota._load_admin_and_role", loader):
            await assert_can_create_user(
                {"role": "reseller", "bot_user_id": 42},
                data_limit=1024**3,
                expire_ts=None,
            )
        loader.assert_not_awaited()

    async def test_pg_staff_create_fails_without_pg_username(self):
        with self.assertRaises(PgQuotaError):
            await assert_can_create_user(
                {"role": "pg_staff", "pg_admin_username": "  "},
                from_template=True,
            )


class DeliverOrderOwnerAssignTests(unittest.IsolatedAsyncioTestCase):
    async def test_shop_delivery_uses_the_main_admin_without_an_owner_transfer(self):
        """A shop order is created by the main panel client and its user stays with that admin."""
        from app.services.orders import deliver_order

        plan = SimpleNamespace(
            id=1,
            data_limit_gb=10,
            duration_days=30,
            pg_template_id=5,
            pg_group_ids=None,
        )
        order = SimpleNamespace(
            id=99,
            status=OrderStatus.PAID.value,
            service_id=None,
            user_id=7,
            reseller_id=42,
            amount=1000,
            discount_code=None,
            note=None,
            plan=plan,
            user=None,
        )
        pg = AsyncMock()
        pg._login_username = "admin"
        pg.create_user_from_template = AsyncMock(
            return_value={"id": 555, "username": "clk_x", "subscription_url": "https://x/sub"}
        )
        pg.set_owner_by_id = AsyncMock(return_value={})
        pg.delete_user_by_id = AsyncMock()

        session = AsyncMock()
        session.add = MagicMock()
        session.flush = AsyncMock()
        session.commit = AsyncMock()
        session.refresh = AsyncMock()
        session.execute = AsyncMock(
            side_effect=[
                MagicMock(scalar_one_or_none=MagicMock(return_value=None)),  # prior-delivery dedup check
                MagicMock(rowcount=1),  # atomic DELIVERING claim
                MagicMock(scalar_one=MagicMock(return_value=order)),
            ]
        )

        # The shop's platform-wallet charge has its own tests; here it only has to settle once.
        reserve = AsyncMock(return_value=order.id)
        settle = AsyncMock()
        failed = AsyncMock()
        with (
            patch("app.services.orders.reserve_for_delivery", new=reserve),
            patch("app.services.orders.settle_for_delivery", new=settle),
            patch("app.services.orders.finish_failed_delivery", new=failed),
            patch("app.services.orders.get_pg", return_value=pg),
            patch("app.services.orders.generate_pg_username", new=AsyncMock(return_value="clk_x")),
            # NOTE: UserService itself must stay the real ORM class here — the
            # delivery path now runs a `select(UserService)` idempotency check
            # before creating a new service record, and SQLAlchemy's select()
            # rejects a Mock/lambda in place of a real mapped class.
            patch("app.services.orders.extract_sub_token", return_value="tok"),
        ):
            result = await deliver_order(session, order)

        pg.create_user_from_template.assert_awaited_once()
        pg.set_owner_by_id.assert_not_awaited()
        pg.delete_user_by_id.assert_not_awaited()
        self.assertEqual(result.status, OrderStatus.DELIVERED.value)
        reserve.assert_awaited_once()
        settle.assert_awaited_once()
        self.assertEqual(settle.await_args.args[1], order.id)
        failed.assert_not_awaited()
        # No commission credit — delivery only touches order/claim executes
        self.assertTrue(session.execute.await_count >= 3)


class SourceWiringGuards(unittest.TestCase):
    def test_bot_pg_users_still_platform_admin_only(self):
        src = Path("app/bot/handlers/admin_pg_users.py").read_text(encoding="utf-8")
        self.assertIn("is_platform_admin as _is_admin", src)
        self.assertIn("if not _is_admin(db_user):", src)


if __name__ == "__main__":
    unittest.main()
