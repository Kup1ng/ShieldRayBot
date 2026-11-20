"""Phase 6A — production-readiness fixes (migration head, stamp guard, secrets)."""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from sqlalchemy import inspect, text

from tests.pgtest import ensure_schema, new_schema, pg_sync_engine, sync_url


def _plans_ddl(conn) -> None:
    conn.execute(
        text(
            """
            CREATE TABLE plans (
                id SERIAL PRIMARY KEY,
                name VARCHAR(128),
                price INTEGER,
                duration_days INTEGER DEFAULT 30,
                is_active BOOLEAN DEFAULT true,
                is_trial BOOLEAN DEFAULT false,
                sort_order INTEGER DEFAULT 0
            )
            """
        )
    )


class AlembicHeadTests(unittest.TestCase):
    def test_alembic_head_is_single_and_includes_principal_removal(self) -> None:
        from alembic.script import ScriptDirectory

        from app.db.alembic_runner import alembic_config, heads

        current_heads = heads()
        self.assertEqual(len(current_heads), 1, f"expected a single alembic head, got {current_heads}")

        script = ScriptDirectory.from_config(alembic_config())
        ancestors = {rev.revision for rev in script.iterate_revisions(current_heads[0], None)}
        self.assertIn("0119_drop_principals", ancestors)

    def test_upgrade_leaves_no_principal_tables(self) -> None:
        from app.db.alembic_runner import upgrade_head

        schema = ensure_schema(new_schema())
        upgrade_head(sync_url(schema))
        sync_eng = pg_sync_engine(schema=schema)
        try:
            tables = set(inspect(sync_eng).get_table_names())
        finally:
            sync_eng.dispose()
        self.assertIn("reseller_profiles", tables)
        for removed in ("org_principals", "org_principal_provisions", "org_principal_web_identities", "pg_staff_access"):
            self.assertNotIn(removed, tables)


class PreAlembicStampTests(unittest.TestCase):
    def test_incomplete_schema_refuses_stamp(self) -> None:
        from app.db.session import _assert_ready_to_stamp_head, _missing_alembic_head_schema

        eng = pg_sync_engine()
        with eng.begin() as conn:
            _plans_ddl(conn)
            missing = _missing_alembic_head_schema(conn)
            self.assertIn("reseller_profiles", missing)
            with self.assertRaises(RuntimeError) as ctx:
                _assert_ready_to_stamp_head(conn)
            self.assertIn("Refusing to stamp", str(ctx.exception))
            self.assertIn("reseller_profiles", str(ctx.exception))
        eng.dispose()

class WebSecretTests(unittest.TestCase):
    def test_external_secret_allowed_when_env_unwritable(self) -> None:
        from app.services import setup_wizard

        token = "external-container-secret-aaaa-bbbb"
        with (
            patch.dict(os.environ, {"WEB_SECRET": token}, clear=False),
            patch.object(setup_wizard, "update_env_keys") as writer,
        ):
            got = setup_wizard.ensure_web_secret()
        self.assertEqual(got, token)
        writer.assert_not_called()

    def test_generated_unpersisted_secret_fails_closed(self) -> None:
        from app.services import setup_wizard

        distinctive = "generated-must-not-leak-zzzzzzzz"
        with (
            patch.object(setup_wizard, "_existing_valid_web_secret", return_value=""),
            patch.object(setup_wizard.secrets, "token_hex", return_value=distinctive),
            patch.object(
                setup_wizard, "update_env_keys", side_effect=OSError("read-only")
            ),
        ):
            with self.assertRaises(setup_wizard.WebSecretPersistenceError) as ctx:
                setup_wizard.ensure_web_secret()
        msg = str(ctx.exception)
        self.assertNotIn(distinctive, msg)
        self.assertNotIn("change-me", msg)
        self.assertIn("WEB_SECRET", msg)

    def test_placeholder_never_accepted(self) -> None:
        from app.services import setup_wizard

        self.assertFalse(setup_wizard._is_usable_web_secret("change-me"))
        self.assertFalse(setup_wizard._is_usable_web_secret(""))
        self.assertTrue(setup_wizard._is_usable_web_secret("a" * 32))
