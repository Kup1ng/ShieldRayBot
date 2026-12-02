"""0119 drops the principal hierarchy and PasarGuard staff web access; it keeps every shop and is safe to repeat."""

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
REVISION = "0119_drop_principals"
DROPPED_TABLES = {"org_principal_web_identities", "org_principal_provisions", "org_principals", "pg_staff_access"}
OWNER_COLUMN_TABLES = ("bot_users", "orders", "tickets", "user_services")


def _load_migration():
    spec = importlib.util.spec_from_file_location("drop_principals", ROOT / f"alembic/versions/{REVISION}.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _columns(conn: sa.Connection, table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(conn).get_columns(table)}


def _rows(conn: sa.Connection, query: str) -> list[tuple]:
    return [tuple(row) for row in conn.execute(sa.text(query)).all()]


EXISTING_SCHEMA = (
    "CREATE TABLE bot_users (id INTEGER PRIMARY KEY, wallet_balance INTEGER NOT NULL DEFAULT 0,"
    " reseller_id INTEGER REFERENCES bot_users(id))",
    "CREATE TABLE reseller_profiles (id INTEGER PRIMARY KEY, user_id INTEGER UNIQUE REFERENCES bot_users(id),"
    " is_active BOOLEAN NOT NULL DEFAULT true, web_username VARCHAR(128))",
    "CREATE TABLE pg_staff_access (id INTEGER PRIMARY KEY, pg_username VARCHAR(128) NOT NULL UNIQUE,"
    " web_username VARCHAR(128) NOT NULL UNIQUE, web_password_hash VARCHAR(255) NOT NULL,"
    " pg_admin_password_enc TEXT, pg_api_key_enc TEXT, pg_role_id INTEGER, is_active BOOLEAN NOT NULL DEFAULT true,"
    " note TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now())",
    "CREATE TABLE org_principals (id INTEGER PRIMARY KEY, parent_id INTEGER REFERENCES org_principals(id),"
    " depth INTEGER NOT NULL, status VARCHAR(32) NOT NULL DEFAULT 'active', pg_username VARCHAR(128),"
    " pg_password_enc TEXT, pg_api_key_enc TEXT,"
    " reseller_profile_id INTEGER UNIQUE REFERENCES reseller_profiles(id),"
    " pg_staff_id INTEGER UNIQUE REFERENCES pg_staff_access(id), bot_user_id INTEGER REFERENCES bot_users(id),"
    " created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now())",
    "CREATE TABLE org_principal_provisions (id INTEGER PRIMARY KEY, idempotency_key VARCHAR(128) NOT NULL UNIQUE,"
    " principal_id INTEGER NOT NULL REFERENCES org_principals(id), pg_username VARCHAR(128) NOT NULL,"
    " pg_role_id INTEGER, created_by_principal_id INTEGER NOT NULL REFERENCES org_principals(id),"
    " status VARCHAR(32) NOT NULL DEFAULT 'completed', created_at TIMESTAMPTZ NOT NULL DEFAULT now())",
    "CREATE TABLE org_principal_web_identities (id INTEGER PRIMARY KEY,"
    " principal_id INTEGER NOT NULL UNIQUE REFERENCES org_principals(id), web_username VARCHAR(128) NOT NULL UNIQUE,"
    " web_password_hash VARCHAR(255) NOT NULL, is_active BOOLEAN NOT NULL DEFAULT true,"
    " created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now())",
    "CREATE TABLE orders (id INTEGER PRIMARY KEY, user_id INTEGER, reseller_id INTEGER,"
    " owner_principal_id INTEGER REFERENCES org_principals(id))",
    "CREATE INDEX ix_orders_owner_principal_id ON orders (owner_principal_id)",
    "ALTER TABLE bot_users ADD COLUMN owner_principal_id INTEGER REFERENCES org_principals(id)",
    "CREATE INDEX ix_bot_users_owner_principal_id ON bot_users (owner_principal_id)",
    "CREATE TABLE tickets (id INTEGER PRIMARY KEY, reseller_id INTEGER,"
    " owner_principal_id INTEGER REFERENCES org_principals(id))",
    "CREATE TABLE user_services (id INTEGER PRIMARY KEY, shop_id INTEGER,"
    " owner_principal_id INTEGER REFERENCES org_principals(id))",
    "CREATE TABLE panel_tickets (id INTEGER PRIMARY KEY, subject VARCHAR(255), status VARCHAR(32) NOT NULL,"
    " opener_role VARCHAR(32) NOT NULL, opener_reseller_user_id INTEGER REFERENCES bot_users(id),"
    " opener_pg_staff_id INTEGER REFERENCES pg_staff_access(id), closed_at TIMESTAMPTZ)",
    "CREATE INDEX ix_panel_tickets_opener_pg_staff_id ON panel_tickets (opener_pg_staff_id)",
    "CREATE TABLE settings (key VARCHAR(128) PRIMARY KEY, value TEXT)",
    "CREATE TABLE reseller_settings (id INTEGER PRIMARY KEY, reseller_user_id INTEGER, key VARCHAR(128), value TEXT)",
    "CREATE TABLE panel_inbox_dismissals (id INTEGER PRIMARY KEY, staff_key VARCHAR(128), alert_key VARCHAR(64))",
)
EXISTING_ROWS = (
    "INSERT INTO bot_users (id, wallet_balance) VALUES (7, 500), (8, 0), (9, 0)",
    "INSERT INTO reseller_profiles (id, user_id, web_username) VALUES (1, 7, 'shop_a'), (2, 8, 'shop_b')",
    "INSERT INTO pg_staff_access (id, pg_username, web_username, web_password_hash, pg_admin_password_enc)"
    " VALUES (1, 'staff_admin', 'staff_web', 'password-hash-value', 'secret-cipher')",
    "INSERT INTO org_principals (id, parent_id, depth, pg_username, pg_password_enc, reseller_profile_id,"
    " pg_staff_id, bot_user_id) VALUES"
    " (1, NULL, 0, NULL, NULL, NULL, NULL, NULL),"
    " (2, 1, 1, 'rep_one', 'rep-cipher', 1, NULL, 7),"
    " (3, 2, 2, 'rep_two', 'rep2-cipher', 2, NULL, 8),"
    " (4, 1, 1, 'staff_admin', NULL, NULL, 1, NULL)",
    "INSERT INTO org_principal_provisions (id, idempotency_key, principal_id, pg_username, created_by_principal_id)"
    " VALUES (1, 'key-1', 2, 'rep_one', 1)",
    "INSERT INTO org_principal_web_identities (id, principal_id, web_username, web_password_hash)"
    " VALUES (1, 2, 'rep_web', 'hash-of-rep')",
    "INSERT INTO orders (id, user_id, reseller_id, owner_principal_id) VALUES (1, 9, 7, 2), (2, 9, NULL, 1)",
    "UPDATE bot_users SET owner_principal_id = 2 WHERE id = 9",
    "INSERT INTO tickets (id, reseller_id, owner_principal_id) VALUES (1, 7, 2)",
    "INSERT INTO user_services (id, shop_id, owner_principal_id) VALUES (1, 7, 2), (2, NULL, NULL)",
    "INSERT INTO panel_tickets (id, subject, status, opener_role, opener_reseller_user_id, opener_pg_staff_id)"
    " VALUES (1, 'a', 'open', 'reseller', 7, NULL), (2, 'b', 'open', 'pg_staff', NULL, 1),"
    " (3, 'c', 'answered', 'pg_staff', NULL, 1), (4, 'd', 'closed', 'pg_staff', NULL, 1)",
    "INSERT INTO settings (key, value) VALUES ('subordinate_report_enabled', '1'), ('btn_res_add_rep', 'x'),"
    " ('btn_style_res_add_rep', 'primary'), ('referral_bonus', '5000')",
    "INSERT INTO reseller_settings (id, reseller_user_id, key, value) VALUES"
    " (1, 7, 'subordinate_report_last', '2026-01-01'), (2, 7, 'welcome_text', 'hi')",
    "INSERT INTO panel_inbox_dismissals (id, staff_key, alert_key) VALUES"
    " (1, 'op:2', 'update'), (2, 'admin:owner', 'update'), (3, 'reseller:b7', 'update')",
)


class DropPrincipalsMigrationTests(unittest.TestCase):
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

    def test_upgrade_twice_drops_tables_columns_and_feature_rows(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
            self._run(conn)
            self.assertFalse(DROPPED_TABLES & set(sa.inspect(conn).get_table_names()))
            for table in OWNER_COLUMN_TABLES:
                self.assertNotIn("owner_principal_id", _columns(conn, table), table)
            self.assertNotIn("opener_pg_staff_id", _columns(conn, "panel_tickets"))
            self.assertEqual(set(conn.execute(sa.text("SELECT key FROM settings")).scalars()), {"referral_bonus"})
            self.assertEqual(set(conn.execute(sa.text("SELECT key FROM reseller_settings")).scalars()), {"welcome_text"})
            self.assertEqual(
                set(conn.execute(sa.text("SELECT staff_key FROM panel_inbox_dismissals")).scalars()),
                {"admin:owner", "reseller:b7"},
            )

    def test_upgrade_keeps_every_shop_wallet_order_and_service(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
            self.assertEqual(
                _rows(conn, "SELECT id, user_id, web_username FROM reseller_profiles ORDER BY id"),
                [(1, 7, "shop_a"), (2, 8, "shop_b")],
            )
            self.assertEqual(
                _rows(conn, "SELECT id, wallet_balance FROM bot_users ORDER BY id"), [(7, 500), (8, 0), (9, 0)]
            )
            self.assertEqual(_rows(conn, "SELECT id, user_id, reseller_id FROM orders ORDER BY id"), [(1, 9, 7), (2, 9, None)])
            self.assertEqual(_rows(conn, "SELECT id, reseller_id FROM tickets"), [(1, 7)])
            self.assertEqual(_rows(conn, "SELECT id, shop_id FROM user_services ORDER BY id"), [(1, 7), (2, None)])

    def test_open_staff_tickets_are_closed_and_history_stays(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
            rows = _rows(conn, "SELECT id, status, opener_role, closed_at IS NOT NULL FROM panel_tickets ORDER BY id")
            self.assertEqual(
                rows,
                [
                    (1, "open", "reseller", False),
                    (2, "closed", "pg_staff", True),
                    (3, "closed", "pg_staff", True),
                    (4, "closed", "pg_staff", False),
                ],
            )

    def test_upgrade_logs_counts_and_admin_names_without_secrets(self) -> None:
        with self.assertLogs("alembic.runtime.migration", level="WARNING") as logs:
            with self.engine.begin() as conn:
                self._run(conn)
        text = "\n".join(logs.output)
        self.assertIn("rep_one", text)
        self.assertIn("rep_two", text)
        self.assertIn("staff_admin", text)
        self.assertIn("'org_principals': 4", text)
        self.assertNotIn("secret-cipher", text)
        self.assertNotIn("rep-cipher", text)
        self.assertNotIn("password-hash-value", text)
        self.assertNotIn("hash-of-rep", text)

    def test_downgrade_twice_recreates_empty_tables_keeps_shops_and_upgrades_again(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
        with self.engine.begin() as conn:
            self._run(conn, down=True)
            self._run(conn, down=True)
            self.assertTrue(DROPPED_TABLES <= set(sa.inspect(conn).get_table_names()))
            for table in DROPPED_TABLES:
                self.assertEqual(conn.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar(), 0, table)
            for table in OWNER_COLUMN_TABLES:
                self.assertIn("owner_principal_id", _columns(conn, table), table)
            self.assertIn("opener_pg_staff_id", _columns(conn, "panel_tickets"))
            self.assertEqual(conn.execute(sa.text("SELECT count(*) FROM reseller_profiles")).scalar(), 2)
            self.assertEqual(
                set(conn.execute(sa.text("SELECT owner_principal_id FROM bot_users")).scalars()), {None}
            )
            indexes = {index["name"] for index in sa.inspect(conn).get_indexes("org_principals")}
            self.assertTrue({"uq_org_principals_single_owner", "uq_org_principals_bot_user_id"} <= indexes)
            self._run(conn)
            self.assertFalse(DROPPED_TABLES & set(sa.inspect(conn).get_table_names()))

    def test_revision_follows_the_package_removal(self) -> None:
        self.assertEqual(self.migration.down_revision, "0118_drop_reseller_packages")


def _head() -> str:
    heads = list(ScriptDirectory.from_config(alembic_config()).get_heads())
    assert len(heads) == 1, heads
    return heads[0]


class DropPrincipalsHeadTests(unittest.TestCase):
    def test_it_is_in_the_single_line_of_history(self) -> None:
        script = ScriptDirectory.from_config(alembic_config())
        self.assertEqual(len(script.get_heads()), 1)
        self.assertIn(REVISION, {rev.revision for rev in script.iterate_revisions(_head(), "base")})

    def test_a_fresh_database_upgrades_twice_steps_back_and_upgrades_again(self) -> None:
        schema = ensure_schema(new_schema())
        url = sync_url(schema)
        upgrade_head(url)
        upgrade_head(url)
        engine = pg_sync_engine(schema=schema)
        self.addCleanup(engine.dispose)
        with engine.connect() as conn:
            self.assertFalse(DROPPED_TABLES & set(sa.inspect(conn).get_table_names()))
            for table in OWNER_COLUMN_TABLES:
                self.assertNotIn("owner_principal_id", _columns(conn, table), table)
        # Step back revision by revision until the principal removal itself is undone.
        while current_revision(url) != REVISION:
            downgrade_one(url)
        downgrade_one(url)
        with engine.connect() as conn:
            self.assertTrue(DROPPED_TABLES <= set(sa.inspect(conn).get_table_names()))
            self.assertIn("owner_principal_id", _columns(conn, "bot_users"))
        upgrade_head(url)
        with engine.connect() as conn:
            version = set(conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalars())
            self.assertEqual(version, {_head()})
            self.assertFalse(DROPPED_TABLES & set(sa.inspect(conn).get_table_names()))


if __name__ == "__main__":
    unittest.main()
