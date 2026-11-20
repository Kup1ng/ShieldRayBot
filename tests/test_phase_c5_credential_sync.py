"""Phase C5 — pg_staff PasarGuard credential storage and client selection."""

from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.pasarguard import PasarGuardError
from app.services.pg_read import (
    PgReadDenied,
    staff_pg_credentials_ready,
    staff_pg_read_client,
)
from app.services.secret_box import encrypt_secret


class StaffPasswordHelperTests(unittest.TestCase):
    def test_ready_when_encrypted(self):
        from app.services.pg_staff_access import staff_has_stored_pg_password

        enc = encrypt_secret("Secret1!aa")
        row = SimpleNamespace(pg_admin_password_enc=enc)
        self.assertTrue(staff_has_stored_pg_password(row))

    def test_not_ready_when_missing(self):
        from app.services.pg_staff_access import staff_has_stored_pg_password

        self.assertFalse(staff_has_stored_pg_password(None))
        self.assertFalse(
            staff_has_stored_pg_password(SimpleNamespace(pg_admin_password_enc=None))
        )
        self.assertFalse(
            staff_has_stored_pg_password(SimpleNamespace(pg_admin_password_enc=""))
        )


class CredentialsReadyFlagTests(unittest.TestCase):
    def test_pg_staff_flag(self):
        self.assertFalse(
            staff_pg_credentials_ready({"role": "pg_staff", "pg_credentials_ready": False})
        )
        self.assertTrue(
            staff_pg_credentials_ready({"role": "pg_staff", "pg_credentials_ready": True})
        )

    def test_admin_ready_and_shop_never_ready(self):
        self.assertFalse(staff_pg_credentials_ready({"role": "admin"}))
        self.assertTrue(
            staff_pg_credentials_ready(
                {
                    "role": "admin",
                    "org_principal_id": 1,
                    "org_depth": 0,
                    "org_parent_id": None,
                    "org_status": "active",
                }
            )
        )
        self.assertFalse(
            staff_pg_credentials_ready({"role": "reseller", "bot_user_id": 1})
        )


class GetPgForStaffTests(unittest.IsolatedAsyncioTestCase):
    async def test_requires_encrypted_password(self):
        from app.services.pasarguard import get_pg_for_staff

        row = SimpleNamespace(
            id=1,
            pg_username="staff1",
            is_active=True,
            pg_admin_password_enc=None,
        )
        session = AsyncMock()
        session.get = AsyncMock(return_value=row)
        with self.assertRaises(PasarGuardError) as ctx:
            await get_pg_for_staff(session, staff_id=1)
        self.assertIn("ذخیره نشده", str(ctx.exception))

    async def test_builds_client_with_decrypted_password(self):
        from app.services.pasarguard import get_pg_for_staff, reset_pg

        reset_pg()
        enc = encrypt_secret("StaffPass1!")
        row = SimpleNamespace(
            id=2,
            pg_username="StaffOne",
            is_active=True,
            pg_admin_password_enc=enc,
        )
        session = AsyncMock()
        session.get = AsyncMock(return_value=row)
        fake = MagicMock()
        fake._token = "t"
        fake.ensure_token = AsyncMock()
        with patch(
            "app.services.pasarguard.PasarGuardClient",
            return_value=fake,
        ) as ctor:
            client = await get_pg_for_staff(session, staff_id=2)
        self.assertIs(client, fake)
        ctor.assert_called_once_with(username="StaffOne", password="StaffPass1!")
        fake.ensure_token.assert_awaited_once()
        reset_pg()


class StaffPgReadWriteWithCredentialsTests(unittest.IsolatedAsyncioTestCase):
    async def test_read_uses_get_pg_for_staff(self):
        fake = object()
        session = MagicMock()
        with patch(
            "app.services.pg_read.get_pg_for_staff",
            new=AsyncMock(return_value=fake),
        ) as m:
            client = await staff_pg_read_client(
                session,
                {
                    "role": "pg_staff",
                    "pg_admin_username": "s1",
                    "pg_staff_id": 9,
                    "pg_credentials_ready": True,
                },
            )
        self.assertIs(client, fake)
        m.assert_awaited_once_with(session, pg_username="s1", staff_id=9)

    async def test_read_without_password_denied(self):
        with patch(
            "app.services.pg_read.get_pg_for_staff",
            new=AsyncMock(side_effect=PasarGuardError("رمز ذخیره نشده")),
        ):
            with self.assertRaises(PgReadDenied):
                await staff_pg_read_client(
                    MagicMock(),
                    {"role": "pg_staff", "pg_admin_username": "s1"},
                )


class SourceGuardsC5(unittest.TestCase):
    def test_model_has_credential_columns(self):
        from app.db.models import PgStaffAccess

        cols = PgStaffAccess.__table__.c.keys()
        self.assertIn("pg_admin_password_enc", cols)
        self.assertIn("pg_role_id", cols)

    def test_alembic_migration_exists(self):
        path = Path("alembic/versions/0002_pg_staff_credentials.py")
        self.assertTrue(path.is_file())
        src = path.read_text(encoding="utf-8")
        self.assertIn("pg_admin_password_enc", src)
        self.assertIn("0001_baseline", src)


if __name__ == "__main__":
    unittest.main()
