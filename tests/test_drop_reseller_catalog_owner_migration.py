"""0122 deletes the shops' own catalog rows, keeps what pointed at them, and drops the owner column; safe to repeat."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy.orm import Session

from app.db.alembic_runner import alembic_config, current_revision, downgrade_one, upgrade_head
from app.db.models import BotUser, OrderStatus
from tests.pgtest import ensure_schema, new_schema, pg_sync_engine, sync_url

ROOT = Path(__file__).resolve().parents[1]
REVISION = "0122_drop_reseller_catalog_owner"
OWNER_COLUMN = "owner_reseller_id"
CATALOG_TABLES = ("plan_categories", "plans", "service_addon_packs")

EXISTING_SCHEMA = (
    "CREATE TABLE bot_users (id INTEGER PRIMARY KEY)",
    "CREATE TABLE plan_categories (id INTEGER PRIMARY KEY, name VARCHAR(128),"
    " owner_reseller_id INTEGER REFERENCES bot_users(id))",
    "CREATE TABLE plans (id INTEGER PRIMARY KEY, name VARCHAR(128),"
    " category_id INTEGER REFERENCES plan_categories(id) ON DELETE SET NULL,"
    " owner_reseller_id INTEGER REFERENCES bot_users(id))",
    "CREATE TABLE service_addon_packs (id INTEGER PRIMARY KEY, name VARCHAR(128),"
    " plan_id INTEGER REFERENCES plans(id) ON DELETE CASCADE,"
    " category_id INTEGER REFERENCES plan_categories(id) ON DELETE SET NULL,"
    " owner_reseller_id INTEGER REFERENCES bot_users(id))",
    "CREATE INDEX ix_plan_categories_owner_reseller_id ON plan_categories (owner_reseller_id)",
    "CREATE INDEX ix_plans_owner_reseller_id ON plans (owner_reseller_id)",
    "CREATE INDEX ix_service_addon_packs_owner_reseller_id ON service_addon_packs (owner_reseller_id)",
    "CREATE TABLE orders (id INTEGER PRIMARY KEY, plan_id INTEGER REFERENCES plans(id), status VARCHAR(32))",
    "CREATE TABLE user_services (id INTEGER PRIMARY KEY, plan_id INTEGER REFERENCES plans(id))",
    "CREATE TABLE reseller_plan_terms (id INTEGER PRIMARY KEY,"
    " plan_id INTEGER NOT NULL REFERENCES plans(id) ON DELETE CASCADE)",
)
EXISTING_ROWS = (
    "INSERT INTO bot_users (id) VALUES (7), (8)",
    "INSERT INTO plan_categories (id, name, owner_reseller_id) VALUES (1, 'owner', NULL), (2, 'shop', 7)",
    "INSERT INTO plans (id, name, category_id, owner_reseller_id) VALUES"
    " (1, 'owner', 1, NULL), (2, 'shop-a', 2, 7), (3, 'shop-old', NULL, 7), (4, 'shop-b', NULL, 8)",
    "INSERT INTO service_addon_packs (id, name, plan_id, owner_reseller_id) VALUES"
    " (1, 'owner plan pack', 1, NULL), (2, 'shop pack', NULL, 8), (3, 'owner general', NULL, NULL)",
    "INSERT INTO orders (id, plan_id, status) VALUES"
    " (1, 1, 'delivered'), (2, 2, 'delivered'), (3, 4, 'awaiting_approval'), (4, 3, 'cancelled')",
    "INSERT INTO user_services (id, plan_id) VALUES (1, 1), (2, 2)",
    "INSERT INTO reseller_plan_terms (id, plan_id) VALUES (1, 1), (2, 4)",
)


def _load_migration():
    spec = importlib.util.spec_from_file_location("drop_reseller_catalog_owner", ROOT / f"alembic/versions/{REVISION}.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _columns(conn: sa.Connection, table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(conn).get_columns(table)}


def _rows(conn: sa.Connection, query: str, **params: object) -> list[tuple]:
    return [tuple(row) for row in conn.execute(sa.text(query), params).all()]


def _owner_parts(conn: sa.Connection, table: str) -> tuple[bool, bool, bool]:
    """Whether ``table`` has the owner column, its index and its foreign key to ``bot_users``."""
    inspector = sa.inspect(conn)
    has_index = any(index["column_names"] == [OWNER_COLUMN] for index in inspector.get_indexes(table))
    has_key = any(
        key["constrained_columns"] == [OWNER_COLUMN] and key["referred_table"] == "bot_users"
        for key in inspector.get_foreign_keys(table)
    )
    return OWNER_COLUMN in _columns(conn, table), has_index, has_key


class DropResellerCatalogOwnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.migration = _load_migration()
        self.engine = pg_sync_engine()
        self.addCleanup(self.engine.dispose)

    def _seed(self) -> None:
        with self.engine.begin() as conn:
            for statement in EXISTING_SCHEMA + EXISTING_ROWS:
                conn.execute(sa.text(statement))

    def _run(self, conn: sa.Connection, *, down: bool = False) -> None:
        with Operations.context(MigrationContext.configure(conn)):
            (self.migration.downgrade if down else self.migration.upgrade)()

    def test_upgrade_twice_deletes_only_shop_rows_and_keeps_what_pointed_at_them(self) -> None:
        self._seed()
        with self.engine.begin() as conn:
            self._run(conn)
            self._run(conn)
            self.assertEqual(_rows(conn, "SELECT id, category_id FROM plans ORDER BY id"), [(1, 1)])
            self.assertEqual(_rows(conn, "SELECT id FROM plan_categories ORDER BY id"), [(1,)])
            self.assertEqual(_rows(conn, "SELECT id, plan_id FROM service_addon_packs ORDER BY id"), [(1, 1), (3, None)])
            self.assertEqual(
                _rows(conn, "SELECT id, plan_id, status FROM orders ORDER BY id"),
                [(1, 1, "delivered"), (2, None, "delivered"), (3, None, "awaiting_approval"), (4, None, "cancelled")],
            )
            self.assertEqual(_rows(conn, "SELECT id, plan_id FROM user_services ORDER BY id"), [(1, 1), (2, None)])
            self.assertEqual(_rows(conn, "SELECT id FROM reseller_plan_terms ORDER BY id"), [(1,)])
            self.assertEqual(_rows(conn, "SELECT id FROM bot_users ORDER BY id"), [(7,), (8,)])
            for table in CATALOG_TABLES:
                self.assertEqual(_owner_parts(conn, table), (False, False, False), table)

    def test_upgrade_logs_the_open_orders_the_detached_rows_and_the_deleted_ids(self) -> None:
        self._seed()
        with self.assertLogs("alembic.runtime.migration", level="WARNING") as logs:
            with self.engine.begin() as conn:
                self._run(conn)
        text = "\n".join(logs.output)
        self.assertIn("1 open orders lose their shop-owned plan, review them: [3]", text)
        self.assertIn("{'orders': 3, 'user_services': 1}", text)
        self.assertIn("deleted 3 shop-owned rows of plans: [2, 3, 4]", text)
        self.assertIn("deleted 1 shop-owned rows of service_addon_packs: [2]", text)
        self.assertIn("deleted 1 shop-owned rows of plan_categories: [2]", text)

    def test_a_database_without_the_tables_is_left_alone(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
            self._run(conn, down=True)
            self.assertEqual(sa.inspect(conn).get_table_names(), [])

    def test_downgrade_twice_re_adds_the_empty_column_with_its_index_and_key(self) -> None:
        self._seed()
        with self.engine.begin() as conn:
            self._run(conn)
            self._run(conn, down=True)
            self._run(conn, down=True)
            for table in CATALOG_TABLES:
                self.assertEqual(_owner_parts(conn, table), (True, True, True), table)
            self.assertEqual(_rows(conn, "SELECT id, owner_reseller_id FROM plans ORDER BY id"), [(1, None)])
            self._run(conn)
            for table in CATALOG_TABLES:
                self.assertEqual(_owner_parts(conn, table), (False, False, False), table)

    def test_revision_follows_the_bar_setting_removal(self) -> None:
        self.assertEqual(self.migration.down_revision, "0121_drop_mobile_bar_setting")


def _head() -> str:
    heads = list(ScriptDirectory.from_config(alembic_config()).get_heads())
    assert len(heads) == 1, heads
    return heads[0]


class DropResellerCatalogOwnerHeadTests(unittest.TestCase):
    def test_it_is_in_the_single_line_of_history(self) -> None:
        script = ScriptDirectory.from_config(alembic_config())
        self.assertEqual(len(script.get_heads()), 1)
        self.assertIn(REVISION, {rev.revision for rev in script.iterate_revisions(_head(), "base")})

    def test_a_fresh_database_upgrades_steps_back_and_upgrades_twice(self) -> None:
        schema = ensure_schema(new_schema())
        url = sync_url(schema)
        upgrade_head(url)
        engine = pg_sync_engine(schema=schema)
        self.addCleanup(engine.dispose)
        with engine.connect() as conn:
            for table in CATALOG_TABLES:
                self.assertEqual(_owner_parts(conn, table), (False, False, False), table)
        # Step back revision by revision until this revision itself is undone.
        while current_revision(url) != REVISION:
            downgrade_one(url)
        downgrade_one(url)
        self.assertEqual(current_revision(url), "0121_drop_mobile_bar_setting")
        with Session(engine) as session:
            shop = BotUser(telegram_id=7001, referral_code="shop7001", role="reseller")
            session.add(shop)
            session.flush()
            # Plain SQL: the models describe the head schema, which has plan columns 0121 lacks.
            plan_id = session.execute(
                sa.text("INSERT INTO plans (name, price, duration_days, is_active, is_trial, sort_order) VALUES ('shop plan', 100, 30, true, false, 0) RETURNING id")
            ).scalar_one()
            # Plain SQL too: later revisions add order columns (delivered_at in 0151) that 0121 lacks.
            order_id = session.execute(
                sa.text("INSERT INTO orders (user_id, plan_id, amount, discount_amount, quantity, status) "
                        "VALUES (:user, :plan, 100, 0, 1, :status) RETURNING id"),
                {"user": shop.id, "plan": plan_id, "status": OrderStatus.PENDING.value},
            ).scalar_one()
            session.commit()
            shop_id = shop.id
        with engine.begin() as conn:
            for table in CATALOG_TABLES:
                self.assertEqual(_owner_parts(conn, table), (True, True, True), table)
            conn.execute(
                sa.text("UPDATE plans SET owner_reseller_id = :shop WHERE id = :plan"), {"shop": shop_id, "plan": plan_id}
            )
        upgrade_head(url)
        upgrade_head(url)
        with engine.connect() as conn:
            self.assertEqual(current_revision(url), _head())
            self.assertEqual(_rows(conn, "SELECT id FROM plans WHERE id = :plan", plan=plan_id), [])
            self.assertEqual(_rows(conn, "SELECT plan_id FROM orders WHERE id = :order", order=order_id), [(None,)])
            for table in CATALOG_TABLES:
                self.assertEqual(_owner_parts(conn, table), (False, False, False), table)


if __name__ == "__main__":
    unittest.main()
