"""Volume and time carry over separately on customer renewals."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace

import sqlalchemy as sa
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Base, Plan
from app.services.renewal_carry import (
    CARRY_TIME,
    CARRY_VOLUME,
    carry_status_text,
    plan_carries,
    plan_carries_remaining_quota,
    set_plan_carry_from_form,
    toggle_plan_carry,
)
from app.services.service_renewals import calculate_renewal, renewal_terms
from tests.pgtest import pg_engine, pg_sync_engine

GB = 1024**3
DAY = 86400
NOW = 1_700_000_000
ROOT = Path(__file__).resolve().parents[1]
INFO = {"status": "active", "data_limit": 100 * GB, "used_traffic": 60 * GB, "expire": NOW + 10 * DAY}


def renew(*, volume: bool, time: bool) -> dict:
    plan = SimpleNamespace(data_limit_gb=50, duration_days=30, carry_remaining_volume=volume, carry_remaining_time=time)
    return calculate_renewal(INFO, renewal_terms(plan), now=NOW)


class CustomerCarryTests(unittest.TestCase):
    def test_volume_carried_time_restarted(self) -> None:
        result = renew(volume=True, time=False)
        self.assertEqual(result["result_remaining_bytes"], 90 * GB)
        self.assertEqual(result["payload"]["expire"], NOW + 30 * DAY)
        self.assertEqual((result["carry_volume"], result["carry_time"], result["carry_remaining"]), (True, False, False))
        self.assertIn("10 روز زمان", result["carry_warning"])
        self.assertNotIn("گیگ حجم باقی‌مانده", result["carry_warning"])

    def test_time_carried_volume_restarted(self) -> None:
        result = renew(volume=False, time=True)
        self.assertEqual(result["result_remaining_bytes"], 50 * GB)
        self.assertEqual(result["payload"]["data_limit"], 110 * GB)
        self.assertEqual(result["payload"]["expire"], NOW + 40 * DAY)
        self.assertIn("40 گیگ حجم", result["carry_warning"])
        self.assertNotIn("روز زمان باقی‌مانده", result["carry_warning"])

    def test_both_carried_has_no_carry_warning(self) -> None:
        result = renew(volume=True, time=True)
        self.assertEqual((result["result_remaining_bytes"], result["payload"]["expire"]), (90 * GB, NOW + 40 * DAY))
        self.assertIsNone(result["carry_warning"])
        self.assertFalse(any("از بین می‌رود" in w for w in result["warnings"]))

    def test_each_row_notes_its_own_part(self) -> None:
        lines = renew(volume=False, time=True)["lines"]
        self.assertIn("(از بین می‌رود)", next(line for line in lines if line.startswith("حجم مانده")))
        self.assertIn("(منتقل می‌شود)", next(line for line in lines if line.startswith("زمان مانده")))

    def test_order_paid_before_the_split_keeps_its_single_flag(self) -> None:
        old_terms = {"version": 1, "volume_bytes": 50 * GB, "duration_seconds": 30 * DAY, "carry_remaining": False}
        result = calculate_renewal(INFO, old_terms, now=NOW)
        self.assertEqual((result["result_remaining_bytes"], result["payload"]["expire"]), (50 * GB, NOW + 30 * DAY))

    def test_terms_freeze_each_switch_and_the_combined_flag(self) -> None:
        terms = renewal_terms(SimpleNamespace(data_limit_gb=10, duration_days=30, carry_remaining_volume=False, carry_remaining_time=True))
        self.assertEqual((terms["carry_volume"], terms["carry_time"], terms["carry_remaining"]), (False, True, False))

    def test_toggle_flips_only_one_part_and_keeps_the_old_column_in_step(self) -> None:
        plan = SimpleNamespace(carry_remaining_volume=True, carry_remaining_time=True)
        toggle_plan_carry(plan, CARRY_TIME)
        self.assertEqual((plan_carries(plan, CARRY_VOLUME), plan_carries(plan, CARRY_TIME)), (True, False))
        self.assertFalse(plan.carry_remaining_quota)
        self.assertIn("زمان: منتقل نمی‌شود", carry_status_text(plan))
        with self.assertRaises(ValueError):
            toggle_plan_carry(plan, "users")

    def test_form_reads_both_switches(self) -> None:
        plan = SimpleNamespace()
        set_plan_carry_from_form(plan, {"carry_remaining_volume": "1"})
        self.assertEqual((plan.carry_remaining_volume, plan.carry_remaining_time), (True, False))

    def test_a_plan_with_only_the_old_switch_uses_it_for_both(self) -> None:
        old = SimpleNamespace(carry_remaining_quota=False)
        self.assertEqual((plan_carries(old, CARRY_VOLUME), plan_carries(old, CARRY_TIME)), (False, False))
        self.assertFalse(plan_carries_remaining_quota(old))


class LegacyInsertTests(unittest.IsolatedAsyncioTestCase):
    async def test_rows_created_with_the_old_switch_copy_it(self) -> None:
        engine = pg_engine()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            plan = Plan(name="old", price=1, duration_days=30, carry_remaining_quota=False)
            fresh = Plan(name="new", price=1, duration_days=30)
            session.add_all([plan, fresh])
            await session.commit()
            self.assertEqual((plan.carry_remaining_volume, plan.carry_remaining_time), (False, False))
            self.assertEqual((fresh.carry_remaining_volume, fresh.carry_remaining_time), (True, True))
        await engine.dispose()


class SplitMigrationTests(unittest.TestCase):
    def test_upgrade_copies_the_old_switch_runs_twice_and_downgrades(self) -> None:
        from alembic.migration import MigrationContext
        from alembic.operations import Operations

        spec = importlib.util.spec_from_file_location("split_carry", ROOT / "alembic/versions/0125_split_renewal_carry.py")
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        engine = pg_sync_engine()
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE plans (id INTEGER PRIMARY KEY, carry_remaining_quota BOOLEAN)"))
            conn.execute(text("INSERT INTO plans VALUES (1, false), (2, true)"))
            with Operations.context(MigrationContext.configure(conn)):
                migration.upgrade()
                conn.execute(text("UPDATE plans SET carry_remaining_time = true WHERE id = 1"))
                migration.upgrade()
                self.assertEqual(
                    conn.execute(text("SELECT carry_remaining_volume, carry_remaining_time FROM plans ORDER BY id")).all(),
                    [(False, True), (True, True)],
                    "a second upgrade does not copy over switches set after the first",
                )
                migration.downgrade()
                self.assertEqual(conn.execute(text("SELECT count(*) FROM plans")).scalar(), 2)
                self.assertNotIn("carry_remaining_volume", {c["name"] for c in sa.inspect(conn).get_columns("plans")})
                migration.upgrade()
        engine.dispose()


if __name__ == "__main__":
    unittest.main()
