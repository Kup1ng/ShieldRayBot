"""0120 adds the reseller discount model and stops shop-owned catalog rows; it is safe to repeat."""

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
REVISION = "0120_reseller_discounts"
NEW_TABLES = {"reseller_plan_terms", "reseller_discount_levels", "reseller_order_charges"}
PROFILE_COLUMNS = {"discount_mode", "discount_percent", "plan_scope"}


def _load_migration():
    spec = importlib.util.spec_from_file_location("reseller_discounts", ROOT / f"alembic/versions/{REVISION}.py")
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
    "CREATE TABLE reseller_profiles (id INTEGER PRIMARY KEY, user_id INTEGER UNIQUE REFERENCES bot_users(id),"
    " is_active BOOLEAN NOT NULL DEFAULT true)",
    "CREATE TABLE plan_categories (id INTEGER PRIMARY KEY, name VARCHAR(128),"
    " owner_reseller_id INTEGER REFERENCES bot_users(id), is_active BOOLEAN NOT NULL DEFAULT true)",
    "CREATE TABLE plans (id INTEGER PRIMARY KEY, name VARCHAR(128), price INTEGER NOT NULL,"
    " owner_reseller_id INTEGER REFERENCES bot_users(id), is_active BOOLEAN NOT NULL DEFAULT true)",
    "CREATE TABLE service_addon_packs (id INTEGER PRIMARY KEY, name VARCHAR(128), price INTEGER NOT NULL,"
    " owner_reseller_id INTEGER REFERENCES bot_users(id), is_active BOOLEAN NOT NULL DEFAULT true)",
    "CREATE TABLE orders (id INTEGER PRIMARY KEY, user_id INTEGER, amount INTEGER, status VARCHAR(32))",
)
EXISTING_ROWS = (
    "INSERT INTO bot_users (id, wallet_balance) VALUES (7, 500), (8, 0)",
    "INSERT INTO reseller_profiles (id, user_id) VALUES (1, 7), (2, 8)",
    "INSERT INTO plan_categories (id, name, owner_reseller_id, is_active) VALUES"
    " (1, 'owner', NULL, true), (2, 'shop', 7, true)",
    "INSERT INTO plans (id, name, price, owner_reseller_id, is_active) VALUES"
    " (1, 'owner', 100, NULL, true), (2, 'shop-a', 90, 7, true), (3, 'shop-old', 80, 7, false),"
    " (4, 'shop-b', 70, 8, true)",
    "INSERT INTO service_addon_packs (id, name, price, owner_reseller_id, is_active) VALUES"
    " (1, 'owner', 10, NULL, true), (2, 'shop', 9, 8, true)",
    "INSERT INTO orders (id, user_id, amount, status) VALUES (1, 7, 100, 'delivered')",
)


class ResellerDiscountsMigrationTests(unittest.TestCase):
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

    def test_upgrade_twice_adds_tables_and_profile_defaults(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
            self._run(conn)
            self.assertTrue(NEW_TABLES <= set(sa.inspect(conn).get_table_names()))
            self.assertTrue(PROFILE_COLUMNS <= _columns(conn, "reseller_profiles"))
            profiles = _rows(conn, "SELECT user_id, discount_mode, discount_percent, plan_scope FROM reseller_profiles ORDER BY id")
            self.assertEqual(profiles, [(7, "level", 0, "all"), (8, "level", 0, "all")])
            indexes = {index["name"] for index in sa.inspect(conn).get_indexes("reseller_order_charges")}
            self.assertIn("ix_reseller_order_charges_settled_month", indexes)

    def test_a_shop_with_its_own_catalog_permission_gets_my_prices_once_and_back_on_downgrade(self) -> None:
        with self.engine.begin() as conn:
            conn.execute(sa.text("ALTER TABLE reseller_profiles ADD COLUMN web_permissions TEXT, ADD COLUMN bot_permissions TEXT"))
            conn.execute(sa.text(
                "UPDATE reseller_profiles SET web_permissions = CASE id WHEN 1 THEN 'dashboard,plans,orders'"
                " ELSE 'orders' END, bot_permissions = CASE id WHEN 1 THEN 'plans,my_prices' ELSE NULL END"
            ))
            self._run(conn)
            self._run(conn)
            query = "SELECT id, web_permissions, bot_permissions FROM reseller_profiles ORDER BY id"
            self.assertEqual(_rows(conn, query), [(1, "dashboard,my_prices,orders", "my_prices"), (2, "orders", None)])
            self._run(conn, down=True)
            self.assertEqual(_rows(conn, query), [(1, "dashboard,plans,orders", "plans"), (2, "orders", None)])

    def test_upgrade_deactivates_only_shop_owned_catalog_rows(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
            self.assertEqual(
                _rows(conn, "SELECT id, is_active FROM plans ORDER BY id"),
                [(1, True), (2, False), (3, False), (4, False)],
            )
            self.assertEqual(_rows(conn, "SELECT id, is_active FROM service_addon_packs ORDER BY id"), [(1, True), (2, False)])
            self.assertEqual(_rows(conn, "SELECT id, is_active FROM plan_categories ORDER BY id"), [(1, True), (2, False)])
            self.assertIn("owner_reseller_id", _columns(conn, "plans"))
            self.assertEqual(conn.execute(sa.text("SELECT sum(wallet_balance) FROM bot_users")).scalar(), 500)

    def test_upgrade_logs_the_deactivated_ids(self) -> None:
        with self.assertLogs("alembic.runtime.migration", level="WARNING") as logs:
            with self.engine.begin() as conn:
                self._run(conn)
        text = "\n".join(logs.output)
        self.assertIn("[2, 4]", text)
        self.assertIn("service_addon_packs: [2]", text)

    def test_checks_refuse_bad_mode_percent_scope_and_duplicate_charge(self) -> None:
        bad = (
            "UPDATE reseller_profiles SET discount_mode = 'payg' WHERE id = 1",
            "UPDATE reseller_profiles SET discount_percent = 101 WHERE id = 1",
            "UPDATE reseller_profiles SET plan_scope = 'some' WHERE id = 1",
            "INSERT INTO reseller_discount_levels (title, min_monthly_amount, discount_percent) VALUES ('x', -1, 5)",
        )
        with self.engine.begin() as conn:
            self._run(conn)
        for statement in bad:
            with self.subTest(statement=statement), self.assertRaises(sa.exc.IntegrityError):
                with self.engine.begin() as conn:
                    conn.execute(sa.text(statement))
        charge = (
            "INSERT INTO reseller_order_charges (order_id, reseller_id, kind, list_amount, percent, charged_amount,"
            " wallet_idempotency_key, month_key) VALUES (1, 7, 'new', 100, 10, 90, 'reseller-charge:1', '1405-08')"
        )
        with self.engine.begin() as conn:
            conn.execute(sa.text(charge))
        with self.assertRaises(sa.exc.IntegrityError), self.engine.begin() as conn:
            conn.execute(sa.text(charge))

    def test_downgrade_twice_drops_the_model_keeps_shops_and_upgrades_again(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
        with self.engine.begin() as conn:
            self._run(conn, down=True)
            self._run(conn, down=True)
            self.assertFalse(NEW_TABLES & set(sa.inspect(conn).get_table_names()))
            self.assertFalse(PROFILE_COLUMNS & _columns(conn, "reseller_profiles"))
            self.assertEqual(conn.execute(sa.text("SELECT count(*) FROM reseller_profiles")).scalar(), 2)
            self.assertEqual(_rows(conn, "SELECT is_active FROM plans WHERE id = 2"), [(False,)])
            self._run(conn)
            self.assertTrue(NEW_TABLES <= set(sa.inspect(conn).get_table_names()))

    def test_revision_follows_the_principal_removal(self) -> None:
        self.assertEqual(self.migration.down_revision, "0119_drop_principals")


def _head() -> str:
    heads = list(ScriptDirectory.from_config(alembic_config()).get_heads())
    assert len(heads) == 1, heads
    return heads[0]


class ResellerDiscountsHeadTests(unittest.TestCase):
    def test_a_fresh_database_upgrades_twice_steps_back_and_upgrades_again(self) -> None:
        schema = ensure_schema(new_schema())
        url = sync_url(schema)
        upgrade_head(url)
        upgrade_head(url)
        engine = pg_sync_engine(schema=schema)
        self.addCleanup(engine.dispose)
        with engine.connect() as conn:
            self.assertTrue(NEW_TABLES <= set(sa.inspect(conn).get_table_names()))
            self.assertTrue(PROFILE_COLUMNS <= _columns(conn, "reseller_profiles"))
        while current_revision(url) != REVISION:
            downgrade_one(url)
        downgrade_one(url)
        with engine.connect() as conn:
            self.assertFalse(NEW_TABLES & set(sa.inspect(conn).get_table_names()))
            self.assertFalse(PROFILE_COLUMNS & _columns(conn, "reseller_profiles"))
        upgrade_head(url)
        with engine.connect() as conn:
            version = set(conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalars())
            self.assertEqual(version, {_head()})
            self.assertTrue(NEW_TABLES <= set(sa.inspect(conn).get_table_names()))


if __name__ == "__main__":
    unittest.main()
