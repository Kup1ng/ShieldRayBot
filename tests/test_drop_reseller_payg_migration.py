"""0117 drops reseller pay-as-you-go billing; it keeps every shop and package and is safe to repeat."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory

from app.db.alembic_runner import alembic_config, current_revision, downgrade_one, upgrade_head
from tests.pgtest import ensure_schema, new_schema, pg_sync_engine, sync_url

ROOT = Path(__file__).resolve().parents[1]
REVISION = "0117_drop_reseller_payg"
PAYG_TABLES = {
    "reseller_charges",
    "payg_panel_snapshots",
    "shop_credit_accounts",
    "credit_events",
    "credit_statements",
    "child_price_plans",
    "reseller_billing_rates",
    "reseller_billing_transactions",
}
PROFILE_PAYG_COLUMNS = {
    "billing_mode",
    "billing_balance",
    "billing_watermark_bytes",
    "billing_low_warned_at",
    "billing_low_warned_level",
    "billing_tick_issue",
    "billing_suspended_at",
    "billing_suspended_user_ids",
    "payg_wallet_linked",
    "child_plan_id",
    "payg_baseline_at",
}
PLAN_PAYG_COLUMNS = {
    "billing_mode",
    "price_per_gb",
    "payg_basis",
    "payg_charge_upfront",
    "payg_user_price",
    "payg_user_price_per_30d",
    "payg_unlimited_price",
}


def _head() -> str:
    heads = list(ScriptDirectory.from_config(alembic_config()).get_heads())
    assert len(heads) == 1, heads
    return heads[0]


def _load_migration():
    spec = importlib.util.spec_from_file_location("drop_reseller_payg", ROOT / f"alembic/versions/{REVISION}.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _columns(conn: sa.Connection, table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(conn).get_columns(table)}


EXISTING_SCHEMA = (
    "CREATE TABLE bot_users (id INTEGER PRIMARY KEY, wallet_balance INTEGER NOT NULL DEFAULT 0)",
    "CREATE TABLE reseller_plans (id INTEGER PRIMARY KEY, name VARCHAR(128), is_active BOOLEAN NOT NULL DEFAULT true,"
    " pg_group_ids VARCHAR(255), billing_mode VARCHAR(16) NOT NULL DEFAULT 'fixed',"
    " price_per_gb INTEGER NOT NULL DEFAULT 0, payg_basis VARCHAR(16) NOT NULL DEFAULT 'traffic',"
    " payg_charge_upfront BOOLEAN NOT NULL DEFAULT false, payg_user_price INTEGER NOT NULL DEFAULT 0,"
    " payg_user_price_per_30d BOOLEAN NOT NULL DEFAULT false, payg_unlimited_price INTEGER)",
    "CREATE TABLE reseller_profiles (id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES bot_users(id),"
    " plan_id INTEGER, is_active BOOLEAN NOT NULL DEFAULT true, billing_mode VARCHAR(16) NOT NULL DEFAULT 'fixed',"
    " billing_balance INTEGER NOT NULL DEFAULT 0, billing_watermark_bytes BIGINT NOT NULL DEFAULT 0,"
    " billing_low_warned_at TIMESTAMPTZ, billing_low_warned_level INTEGER, billing_tick_issue VARCHAR(32),"
    " billing_suspended_at TIMESTAMPTZ, billing_suspended_user_ids TEXT,"
    " payg_wallet_linked BOOLEAN NOT NULL DEFAULT false, child_plan_id INTEGER, payg_baseline_at TIMESTAMPTZ)",
    "CREATE TABLE settings (key VARCHAR(128) PRIMARY KEY, value TEXT)",
    "CREATE TABLE reseller_settings (id INTEGER PRIMARY KEY, reseller_user_id INTEGER, key VARCHAR(128), value TEXT)",
    "CREATE TABLE panel_inbox_dismissals (id INTEGER PRIMARY KEY, alert_key VARCHAR(64))",
    "CREATE TABLE reseller_billing_transactions (id INTEGER PRIMARY KEY, reseller_user_id INTEGER, amount INTEGER)",
    "CREATE TABLE reseller_charges (id INTEGER PRIMARY KEY, shop_id INTEGER, amount INTEGER)",
    "CREATE TABLE shop_credit_accounts (id INTEGER PRIMARY KEY, shop_id INTEGER, credit_limit INTEGER)",
)
EXISTING_ROWS = (
    "INSERT INTO bot_users (id, wallet_balance) VALUES (7, 500), (8, 0)",
    "INSERT INTO reseller_plans (id, name, billing_mode, price_per_gb) VALUES (1, 'fixed', 'fixed', 0), (2, 'payg', 'payg', 900)",
    "INSERT INTO reseller_profiles (id, user_id, plan_id, billing_mode, billing_suspended_at)"
    " VALUES (1, 7, 2, 'payg', now()), (2, 8, 1, 'fixed', NULL)",
    "INSERT INTO settings (key, value) VALUES ('billing_enabled', '1'), ('credit_due_days', '7'),"
    " ('btn_res_billing', 'x'), ('btn_style_plan_res_payg', 'primary'), ('referral_bonus', '5000')",
    "INSERT INTO reseller_settings (id, reseller_user_id, key, value) VALUES (1, 7, 'btn_res_billing', 'x'),"
    " (2, 7, 'welcome_text', 'hi')",
    "INSERT INTO panel_inbox_dismissals (id, alert_key) VALUES (1, 'payg_low'), (2, 'update')",
    "INSERT INTO reseller_billing_transactions (id, reseller_user_id, amount) VALUES (1, 7, 100)",
    "INSERT INTO reseller_charges (id, shop_id, amount) VALUES (1, 7, 100)",
    "INSERT INTO shop_credit_accounts (id, shop_id, credit_limit) VALUES (1, 7, 1000)",
)


class DropResellerPaygMigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.migration = _load_migration()
        self.engine = pg_sync_engine()
        self.addCleanup(self.engine.dispose)
        with self.engine.begin() as conn:
            for statement in EXISTING_SCHEMA + EXISTING_ROWS:
                conn.execute(sa.text(statement))

    def _run(self, conn: sa.Connection, *, down: bool = False) -> None:
        with Operations.context(MigrationContext.configure(conn)):
            (self.migration.downgrade if down else self.migration.upgrade)()

    def test_upgrade_twice_drops_payg_tables_columns_and_settings(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
            self._run(conn)
            self.assertFalse(PAYG_TABLES & set(sa.inspect(conn).get_table_names()))
            self.assertFalse(PROFILE_PAYG_COLUMNS & _columns(conn, "reseller_profiles"))
            self.assertFalse(PLAN_PAYG_COLUMNS & _columns(conn, "reseller_plans"))
            self.assertIn("pg_group_ids", _columns(conn, "reseller_plans"))
            settings = set(conn.execute(sa.text("SELECT key FROM settings")).scalars())
            self.assertEqual(settings, {"referral_bonus"})
            shop_keys = set(conn.execute(sa.text("SELECT key FROM reseller_settings")).scalars())
            self.assertEqual(shop_keys, {"welcome_text"})
            alerts = set(conn.execute(sa.text("SELECT alert_key FROM panel_inbox_dismissals")).scalars())
            self.assertEqual(alerts, {"update"})

    def test_upgrade_keeps_every_shop_and_wallet_and_switches_off_payg_packages(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
            shops = conn.execute(sa.text("SELECT user_id, plan_id, is_active FROM reseller_profiles ORDER BY id")).all()
            self.assertEqual([tuple(row) for row in shops], [(7, 2, True), (8, 1, True)])
            wallets = conn.execute(sa.text("SELECT id, wallet_balance FROM bot_users ORDER BY id")).all()
            self.assertEqual([tuple(row) for row in wallets], [(7, 500), (8, 0)])
            plans = conn.execute(sa.text("SELECT id, is_active FROM reseller_plans ORDER BY id")).all()
            self.assertEqual([tuple(row) for row in plans], [(1, True), (2, False)])

    def test_downgrade_twice_recreates_empty_tables_keeps_shops_and_upgrades_again(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
        with self.engine.begin() as conn:
            self._run(conn, down=True)
            self._run(conn, down=True)
            self.assertTrue(PAYG_TABLES <= set(sa.inspect(conn).get_table_names()))
            self.assertTrue(PROFILE_PAYG_COLUMNS <= _columns(conn, "reseller_profiles"))
            self.assertTrue(PLAN_PAYG_COLUMNS <= _columns(conn, "reseller_plans"))
            for table in PAYG_TABLES:
                self.assertEqual(conn.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar(), 0, table)
            modes = set(conn.execute(sa.text("SELECT billing_mode FROM reseller_profiles")).scalars())
            self.assertEqual(modes, {"fixed"})
            self.assertEqual(conn.execute(sa.text("SELECT count(*) FROM reseller_profiles")).scalar(), 2)
            self._run(conn)
            self.assertFalse(PAYG_TABLES & set(sa.inspect(conn).get_table_names()))

    def test_revision_follows_the_entry_approvals_merge(self) -> None:
        self.assertEqual(self.migration.down_revision, "0116_merge_entry_approvals")


class DropResellerPaygHeadTests(unittest.TestCase):
    def test_it_is_in_the_single_line_of_history(self) -> None:
        script = ScriptDirectory.from_config(alembic_config())
        self.assertIn(REVISION, {rev.revision for rev in script.iterate_revisions(_head(), "base")})

    def test_a_fresh_database_upgrades_twice_steps_back_and_upgrades_again(self) -> None:
        schema = ensure_schema(new_schema())
        url = sync_url(schema)
        upgrade_head(url)
        upgrade_head(url)
        engine = pg_sync_engine(schema=schema)
        self.addCleanup(engine.dispose)
        with engine.connect() as conn:
            self.assertFalse(PAYG_TABLES & set(sa.inspect(conn).get_table_names()))
            self.assertFalse(PROFILE_PAYG_COLUMNS & _columns(conn, "reseller_profiles"))
        # Step back revision by revision until the PAYG removal itself is undone.
        while current_revision(url) != REVISION:
            downgrade_one(url)
        downgrade_one(url)
        with engine.connect() as conn:
            self.assertTrue(PAYG_TABLES <= set(sa.inspect(conn).get_table_names()))
        upgrade_head(url)
        with engine.connect() as conn:
            version = set(conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalars())
            self.assertEqual(version, {_head()})
            self.assertFalse(PAYG_TABLES & set(sa.inspect(conn).get_table_names()))
            self.assertFalse(PROFILE_PAYG_COLUMNS & _columns(conn, "reseller_profiles"))


if __name__ == "__main__":
    unittest.main()
