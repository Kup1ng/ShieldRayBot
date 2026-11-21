"""0121 deletes the saved order of the removed phone bottom bar and nothing else; it is safe to repeat."""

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
REVISION = "0121_drop_mobile_bar_setting"
BAR_KEY = "panel_mobile_bar"


def _load_migration():
    spec = importlib.util.spec_from_file_location("drop_mobile_bar_setting", ROOT / f"alembic/versions/{REVISION}.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _settings(conn: sa.Connection) -> dict[str, str]:
    return {key: value for key, value in conn.execute(sa.text("SELECT key, value FROM settings ORDER BY key"))}


class DropMobileBarSettingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.migration = _load_migration()
        self.engine = pg_sync_engine()
        self.addCleanup(self.engine.dispose)

    def _run(self, conn: sa.Connection, *, down: bool = False) -> None:
        with Operations.context(MigrationContext.configure(conn)):
            (self.migration.downgrade if down else self.migration.upgrade)()

    def test_upgrade_twice_deletes_only_the_bar_order(self) -> None:
        with self.engine.begin() as conn:
            conn.execute(sa.text("CREATE TABLE settings (key VARCHAR(128) PRIMARY KEY, value TEXT)"))
            conn.execute(sa.text(
                "INSERT INTO settings (key, value) VALUES"
                " ('panel_mobile_bar', 'plans,tickets'), ('panel_title', 'ShieldRay'), ('mini_app_enabled', '1')"
            ))
            self._run(conn)
            self._run(conn)
            self.assertEqual(_settings(conn), {"mini_app_enabled": "1", "panel_title": "ShieldRay"})

    def test_a_database_without_the_settings_table_is_left_alone(self) -> None:
        with self.engine.begin() as conn:
            self._run(conn)
            self._run(conn, down=True)
            self.assertNotIn("settings", sa.inspect(conn).get_table_names())

    def test_downgrade_keeps_the_other_settings(self) -> None:
        with self.engine.begin() as conn:
            conn.execute(sa.text("CREATE TABLE settings (key VARCHAR(128) PRIMARY KEY, value TEXT)"))
            conn.execute(sa.text("INSERT INTO settings (key, value) VALUES ('panel_title', 'ShieldRay')"))
            self._run(conn)
            self._run(conn, down=True)
            self._run(conn, down=True)
            self.assertEqual(_settings(conn), {"panel_title": "ShieldRay"})

    def test_revision_follows_the_discount_model(self) -> None:
        self.assertEqual(self.migration.down_revision, "0120_reseller_discounts")


class DropMobileBarSettingHeadTests(unittest.TestCase):
    def test_it_is_the_single_head(self) -> None:
        script = ScriptDirectory.from_config(alembic_config())
        self.assertEqual(list(script.get_heads()), [REVISION])

    def test_a_fresh_database_upgrades_twice_steps_back_and_upgrades_again(self) -> None:
        schema = ensure_schema(new_schema())
        url = sync_url(schema)
        upgrade_head(url)
        engine = pg_sync_engine(schema=schema)
        self.addCleanup(engine.dispose)
        with engine.begin() as conn:
            conn.execute(sa.text("INSERT INTO settings (key, value) VALUES (:key, 'plans')"), {"key": BAR_KEY})
        downgrade_one(url)
        self.assertEqual(current_revision(url), "0120_reseller_discounts")
        upgrade_head(url)
        upgrade_head(url)
        with engine.connect() as conn:
            self.assertNotIn(BAR_KEY, _settings(conn))
            self.assertEqual(current_revision(url), REVISION)


if __name__ == "__main__":
    unittest.main()
