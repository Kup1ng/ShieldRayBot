"""0118 drops reseller packages and per-reseller panel admins; it keeps every shop and is safe to repeat."""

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
REVISION = "0118_drop_reseller_packages"
PACKAGE_TABLES = {"reseller_plans", "reseller_plan_extra_packs", "pg_admin_subscriptions", "volume_holds"}
PROFILE_COLUMNS = {
    "pg_admin_username",
    "pg_admin_password_enc",
    "pg_api_key_enc",
    "pg_role_id",
    "share_pg_panel_url",
    "allow_pg_panel_access",
    "pg_password_rotation_enc",
    "plan_id",
    "capacity_warned_at",
    "allow_volume_oversell",
    "external_allocated_bytes",
    "external_alloc_synced_at",
}
APPLICATION_COLUMNS = {"plan_id", "order_id"}


def _load_migration():
    spec = importlib.util.spec_from_file_location("drop_reseller_packages", ROOT / f"alembic/versions/{REVISION}.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _columns(conn: sa.Connection, table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(conn).get_columns(table)}


def _rows(conn: sa.Connection, query: str) -> list[tuple]:
    return [tuple(row) for row in conn.execute(sa.text(query)).all()]


EXISTING_SCHEMA = (
    "CREATE TABLE bot_users (id INTEGER PRIMARY KEY, wallet_balance INTEGER NOT NULL DEFAULT 0)",
    "CREATE TABLE plan_categories (id INTEGER PRIMARY KEY, name VARCHAR(128), audience VARCHAR(16) NOT NULL DEFAULT 'users')",
    "CREATE TABLE reseller_plans (id INTEGER PRIMARY KEY, name VARCHAR(128),"
    " category_id INTEGER REFERENCES plan_categories(id) ON DELETE SET NULL)",
    "CREATE TABLE reseller_plan_extra_packs (id INTEGER PRIMARY KEY,"
    " plan_id INTEGER NOT NULL REFERENCES reseller_plans(id) ON DELETE CASCADE, kind VARCHAR(16), amount INTEGER)",
    "CREATE TABLE pg_admin_subscriptions (id INTEGER PRIMARY KEY, pg_username VARCHAR(128) UNIQUE,"
    " plan_id INTEGER REFERENCES reseller_plans(id))",
    "CREATE TABLE volume_holds (id INTEGER PRIMARY KEY, shop_id INTEGER NOT NULL, hold_key VARCHAR(96) UNIQUE,"
    " bytes BIGINT NOT NULL)",
    "CREATE TABLE reseller_profiles (id INTEGER PRIMARY KEY, user_id INTEGER UNIQUE REFERENCES bot_users(id),"
    " is_active BOOLEAN NOT NULL DEFAULT true, web_username VARCHAR(128),"
    " pg_admin_username VARCHAR(128), pg_admin_password_enc TEXT, pg_api_key_enc TEXT, pg_role_id INTEGER,"
    " share_pg_panel_url BOOLEAN NOT NULL DEFAULT false, allow_pg_panel_access BOOLEAN NOT NULL DEFAULT true,"
    " pg_password_rotation_enc TEXT, plan_id INTEGER REFERENCES reseller_plans(id), capacity_warned_at TIMESTAMPTZ,"
    " allow_volume_oversell BOOLEAN NOT NULL DEFAULT true, external_allocated_bytes BIGINT NOT NULL DEFAULT 0,"
    " external_alloc_synced_at TIMESTAMPTZ)",
    "CREATE TABLE orders (id INTEGER PRIMARY KEY, user_id INTEGER, amount INTEGER, status VARCHAR(32), note TEXT,"
    " service_mutation_pending BOOLEAN NOT NULL DEFAULT false, updated_at TIMESTAMPTZ DEFAULT '2026-01-01')",
    "CREATE TABLE payments (id INTEGER PRIMARY KEY, order_id INTEGER, status VARCHAR(32), review_note TEXT)",
    "CREATE TABLE reseller_applications (id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES bot_users(id),"
    " plan_id INTEGER NOT NULL REFERENCES reseller_plans(id), status VARCHAR(32), order_id INTEGER REFERENCES orders(id),"
    " note TEXT, admin_note TEXT)",
    "CREATE INDEX ix_reseller_applications_plan_id ON reseller_applications (plan_id)",
    "CREATE TABLE settings (key VARCHAR(128) PRIMARY KEY, value TEXT)",
    "CREATE TABLE reseller_settings (id INTEGER PRIMARY KEY, reseller_user_id INTEGER, key VARCHAR(128), value TEXT)",
    "CREATE TABLE panel_inbox_dismissals (id INTEGER PRIMARY KEY, alert_key VARCHAR(64))",
    "CREATE TABLE panel_alert_states (id INTEGER PRIMARY KEY, scope_key VARCHAR(32), alert VARCHAR(32))",
)
EXISTING_ROWS = (
    "INSERT INTO bot_users (id, wallet_balance) VALUES (7, 500), (8, 0), (9, 0), (10, 0)",
    "INSERT INTO plan_categories (id, name, audience) VALUES (1, 'packages', 'resellers'), (2, 'vip', 'users')",
    "INSERT INTO reseller_plans (id, name, category_id) VALUES (1, 'silver', 1)",
    "INSERT INTO reseller_plan_extra_packs (id, plan_id, kind, amount) VALUES (1, 1, 'gb', 10)",
    "INSERT INTO pg_admin_subscriptions (id, pg_username, plan_id) VALUES (1, 'shop_a', 1)",
    "INSERT INTO volume_holds (id, shop_id, hold_key, bytes) VALUES (1, 7, 'order:1', 1)",
    "INSERT INTO reseller_profiles (id, user_id, web_username, pg_admin_username, pg_admin_password_enc, plan_id)"
    " VALUES (1, 7, 'shop_a', 'shop_a', 'secret-cipher', 1), (2, 8, 'shop_b', NULL, NULL, NULL)",
    "INSERT INTO orders (id, user_id, amount, status, note) VALUES"
    " (1, 9, 100, 'pending', 'res_cap:gb:5'),"
    " (2, 9, 200, 'awaiting_receipt', 'res_pkg:1:3'),"
    " (3, 10, 300, 'paid', 'reseller_app:3'),"
    " (4, 7, 400, 'delivering', 'res_cap:users:2'),"
    " (5, 7, 500, 'delivered', 'res_pkg:1:2'),"
    " (6, 9, 600, 'pending', 'renew:42'),"
    " (7, 9, 700, 'paid', NULL)",
    "UPDATE orders SET service_mutation_pending = true WHERE id = 4",
    "INSERT INTO payments (id, order_id, status) VALUES (1, 2, 'pending'), (2, 3, 'approved'), (3, 6, 'pending')",
    "INSERT INTO reseller_applications (id, user_id, plan_id, status, order_id) VALUES"
    " (1, 9, 1, 'pending_payment', 2), (2, 10, 1, 'provisioning', 3), (3, 9, 1, 'approved', NULL),"
    " (4, 10, 1, 'awaiting_approval', NULL)",
    "INSERT INTO settings (key, value) VALUES ('capacity_warn_pct', '80'), ('reseller_pg_panel_base_url', 'x'),"
    " ('btn_res_renew', 'x'), ('btn_style_plan_res_fixed', 'primary'), ('referral_bonus', '5000')",
    "INSERT INTO reseller_settings (id, reseller_user_id, key, value) VALUES (1, 7, 'notify_panel_capacity', '1'),"
    " (2, 7, 'welcome_text', 'hi')",
    "INSERT INTO panel_inbox_dismissals (id, alert_key) VALUES (1, 'capacity_warn'), (2, 'update')",
    "INSERT INTO panel_alert_states (id, scope_key, alert) VALUES (1, 'shop:7', 'capacity'), (2, 'platform', 'update')",
)


class DropResellerPackagesMigrationTests(unittest.TestCase):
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

    def test_upgrade_twice_drops_tables_columns_and_package_rows(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
            self._run(conn)
            self.assertFalse(PACKAGE_TABLES & set(sa.inspect(conn).get_table_names()))
            self.assertFalse(PROFILE_COLUMNS & _columns(conn, "reseller_profiles"))
            self.assertFalse(APPLICATION_COLUMNS & _columns(conn, "reseller_applications"))
            self.assertEqual(set(conn.execute(sa.text("SELECT key FROM settings")).scalars()), {"referral_bonus"})
            self.assertEqual(set(conn.execute(sa.text("SELECT key FROM reseller_settings")).scalars()), {"welcome_text"})
            self.assertEqual(set(conn.execute(sa.text("SELECT alert_key FROM panel_inbox_dismissals")).scalars()), {"update"})
            self.assertEqual(set(conn.execute(sa.text("SELECT alert FROM panel_alert_states")).scalars()), {"update"})
            self.assertEqual(_rows(conn, "SELECT id, audience FROM plan_categories"), [(2, "users")])

    def test_upgrade_keeps_every_shop_and_wallet(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
            shops = _rows(conn, "SELECT id, user_id, web_username, is_active FROM reseller_profiles ORDER BY id")
            self.assertEqual(shops, [(1, 7, "shop_a", True), (2, 8, "shop_b", True)])
            wallets = _rows(conn, "SELECT id, wallet_balance FROM bot_users ORDER BY id")
            self.assertEqual(wallets, [(7, 500), (8, 0), (9, 0), (10, 0)])

    def test_open_package_orders_are_cancelled_or_left_paid_without_moving_money(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
            orders = _rows(conn, "SELECT id, status, service_mutation_pending FROM orders ORDER BY id")
            self.assertEqual(
                orders,
                [
                    (1, "cancelled", False),
                    (2, "cancelled", False),
                    (3, "paid", False),
                    (4, "paid", False),
                    (5, "delivered", False),
                    (6, "pending", False),
                    (7, "paid", False),
                ],
            )
            payments = _rows(conn, "SELECT id, status FROM payments ORDER BY id")
            self.assertEqual(payments, [(1, "rejected"), (2, "approved"), (3, "pending")])
            self.assertEqual(conn.execute(sa.text("SELECT sum(wallet_balance) FROM bot_users")).scalar(), 500)

    def test_paid_orders_keep_their_last_update_time_so_the_stuck_list_shows_them(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
            stamps = set(conn.execute(sa.text("SELECT updated_at FROM orders WHERE id IN (3, 4)")).scalars())
            self.assertEqual(len(stamps), 1)
            self.assertEqual(next(iter(stamps)).year, 2026)

    def test_applications_waiting_for_payment_cancelled_and_provisioning_back_to_approval(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
            apps = _rows(conn, "SELECT id, status FROM reseller_applications ORDER BY id")
            self.assertEqual(
                apps, [(1, "cancelled"), (2, "awaiting_approval"), (3, "approved"), (4, "awaiting_approval")]
            )
            note = conn.execute(sa.text("SELECT admin_note FROM reseller_applications WHERE id = 1")).scalar()
            self.assertIn("reseller packages removed", note)

    def test_upgrade_logs_dropped_admin_names_and_paid_orders_without_secrets(self) -> None:
        with self.assertLogs("alembic.runtime.migration", level="WARNING") as logs:
            with self.engine.begin() as conn:
                self._run(conn)
        text = "\n".join(logs.output)
        self.assertIn("shop_a", text)
        self.assertIn("(3, 10, 300)", text)
        self.assertIn("(4, 7, 400)", text)
        self.assertIn("[1]", text)
        self.assertNotIn("secret-cipher", text)

    def test_downgrade_twice_recreates_empty_tables_keeps_shops_and_upgrades_again(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
        with self.engine.begin() as conn:
            self._run(conn, down=True)
            self._run(conn, down=True)
            self.assertTrue(PACKAGE_TABLES <= set(sa.inspect(conn).get_table_names()))
            self.assertTrue(PROFILE_COLUMNS <= _columns(conn, "reseller_profiles"))
            self.assertTrue(APPLICATION_COLUMNS <= _columns(conn, "reseller_applications"))
            for table in PACKAGE_TABLES:
                self.assertEqual(conn.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar(), 0, table)
            self.assertEqual(
                set(conn.execute(sa.text("SELECT allow_pg_panel_access FROM reseller_profiles")).scalars()), {True}
            )
            self.assertEqual(conn.execute(sa.text("SELECT count(*) FROM reseller_profiles")).scalar(), 2)
            self.assertEqual(
                set(conn.execute(sa.text("SELECT plan_id FROM reseller_applications")).scalars()), {None}
            )
            self._run(conn)
            self.assertFalse(PACKAGE_TABLES & set(sa.inspect(conn).get_table_names()))

    def test_revision_follows_the_payg_removal(self) -> None:
        self.assertEqual(self.migration.down_revision, "0117_drop_reseller_payg")


def _head() -> str:
    heads = list(ScriptDirectory.from_config(alembic_config()).get_heads())
    assert len(heads) == 1, heads
    return heads[0]


class DropResellerPackagesHeadTests(unittest.TestCase):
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
            self.assertFalse(PACKAGE_TABLES & set(sa.inspect(conn).get_table_names()))
            self.assertFalse(PROFILE_COLUMNS & _columns(conn, "reseller_profiles"))
            self.assertFalse(APPLICATION_COLUMNS & _columns(conn, "reseller_applications"))
        # Step back revision by revision until the package removal itself is undone.
        while current_revision(url) != REVISION:
            downgrade_one(url)
        downgrade_one(url)
        with engine.connect() as conn:
            self.assertTrue(PACKAGE_TABLES <= set(sa.inspect(conn).get_table_names()))
            self.assertTrue(PROFILE_COLUMNS <= _columns(conn, "reseller_profiles"))
        upgrade_head(url)
        with engine.connect() as conn:
            version = set(conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalars())
            self.assertEqual(version, {_head()})
            self.assertFalse(PACKAGE_TABLES & set(sa.inspect(conn).get_table_names()))


if __name__ == "__main__":
    unittest.main()
