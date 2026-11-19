"""The web panel has no PasarGuard management pages: only the owner's panel connection entry is left.

PasarGuard staff and principal web logins existed only to open those pages, so they no longer
sign in, and a session cookie issued for them before is turned away.
"""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, patch

import httpx
from itsdangerous import URLSafeTimedSerializer
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api import app as app_module
from app.db import Base
from app.db.models import PgStaffAccess, ResellerPlan, ResellerProfile
from app.services.pg_staff_access import conflict_message_for_reseller_link
from app.services.resellers import provision_existing_pg_admin
from app.services.setup_wizard import ensure_web_secret
from app.services.web_auth import hash_password
from tests.pgtest import pg_engine

SESSION_VERSION = "session-version"
OWNER_SESSION = {
    "role": "admin", "sv": SESSION_VERSION, "org_principal_id": 1, "org_depth": 0,
    "org_parent_id": None, "org_status": "active",
}
PG_STAFF_SESSION = {"role": "pg_staff", "username": "pgadmin", "pg_permissions": ["pg_users", "pg_overview"]}
PRINCIPAL_SESSION = {"role": "principal", "username": "level1", "web_identity_id": 1, "pg_permissions": ["pg_users"]}
STAFF_PASSWORD = "Staff-Password-123"
REMOVED_PAGES = (
    "/pg", "/pg/users", "/pg/admins", "/pg/nodes", "/pg/groups", "/pg/hosts", "/pg/templates", "/pg/inbounds",
    "/api/panel/pg", "/api/panel/pg/users", "/api/panel/pg/admins", "/api/panel/pg/nodes",
)
REMOVED_POSTS = ("/pg/users", "/pg/admins", "/pg/users/bulk-action", "/pg/nodes/bulk-action", "/pg/admins/alice/web-access/staff")


class RemovedPasarGuardPagesTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        Session = async_sessionmaker(self.engine, expire_on_commit=False)
        async with Session() as session:
            session.add(PgStaffAccess(
                pg_username="pgadmin", web_username="pgadmin", web_password_hash=hash_password(STAFF_PASSWORD),
                is_active=True,
            ))
            await session.commit()
        for target, value in (
            ("SessionLocal", Session),
            ("admin_session_version", lambda: SESSION_VERSION),
            ("is_setup_complete", lambda: True),
            ("verify_web_admin", lambda _user, _password: False),
        ):
            patcher = patch.object(app_module, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.signer = URLSafeTimedSerializer(ensure_web_secret(), salt="pgclock-session")
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app_module.create_api_app()),
            base_url="http://panel.test", follow_redirects=False,
        )

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        await self.engine.dispose()

    def headers(self, session_payload: dict | None = None) -> dict[str, str]:
        cookie = "csrf=token"
        if session_payload is not None:
            cookie = f"session={self.signer.dumps(session_payload)}; {cookie}"
        return {"cookie": cookie, "x-csrf-token": "token", "origin": "http://panel.test"}

    async def test_the_pasarguard_pages_and_their_data_endpoints_are_gone(self) -> None:
        for path in REMOVED_PAGES:
            response = await self.client.get(path, headers=self.headers(OWNER_SESSION))
            self.assertEqual(response.status_code, 404, path)
        for path in REMOVED_POSTS:
            response = await self.client.post(path, headers=self.headers(OWNER_SESSION), data={"ids": "1"})
            self.assertIn(response.status_code, {404, 405}, path)

    async def test_a_pasarguard_staff_or_principal_session_is_signed_out(self) -> None:
        for payload in (PG_STAFF_SESSION, PRINCIPAL_SESSION):
            for path in ("/home", "/api/panel/session", "/security"):
                response = await self.client.get(path, headers=self.headers(payload))
                self.assertEqual(response.status_code, 303, (payload["role"], path))
                self.assertTrue(response.headers["location"].startswith("/login"), (payload["role"], path))
                self.assertIn('session=""', response.headers.get("set-cookie", ""), (payload["role"], path))

    async def test_pasarguard_staff_credentials_no_longer_open_a_session(self) -> None:
        response = await self.client.post(
            "/login", headers=self.headers(), data={"username": "pgadmin", "password": STAFF_PASSWORD},
        )
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("session=", response.headers.get("set-cookie", "").replace('session=""', ""))



class FakeOwnerPanel:
    """PasarGuard stand-in for linking an existing admin: accepts password changes."""

    async def modify_admin(self, username: str, payload: dict) -> None:
        return None


class LeftoverStaffAccessTests(unittest.IsolatedAsyncioTestCase):
    """A staff-access row from the removed PasarGuard pages no longer blocks linking that admin to a shop."""

    PG_ADMIN = "leftover_admin"

    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False, class_=AsyncSession)
        async with self.Session() as session:
            # The old grant used the PasarGuard username as the web username too.
            session.add(PgStaffAccess(
                pg_username=self.PG_ADMIN, web_username=self.PG_ADMIN,
                web_password_hash=hash_password(STAFF_PASSWORD), is_active=True,
            ))
            plan = ResellerPlan(name="fixed", billing_mode="fixed", price_per_gb=0, is_active=True)
            session.add(plan)
            await session.commit()
            self.plan_id = int(plan.id)
        for target, value in (
            ("app.services.pasarguard.get_pg", lambda: FakeOwnerPanel()),
            ("app.services.pg_staff_access.resolve_pg_role_id_for_admin", AsyncMock(return_value=None)),
            ("app.services.pg_admin_subscription.start_or_refresh_subscription", AsyncMock()),
        ):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def link(self):
        async with self.Session() as session:
            return await provision_existing_pg_admin(
                session, pg_username=self.PG_ADMIN, web_username=self.PG_ADMIN,
                password="Str0ng-Passw0rd!", plan_id=self.plan_id,
            )

    async def test_the_link_check_does_not_name_a_leftover_staff_row(self) -> None:
        async with self.Session() as session:
            self.assertIsNone(await conflict_message_for_reseller_link(session, self.PG_ADMIN))

    async def test_a_leftover_row_does_not_block_linking_and_linking_twice_keeps_one_shop(self) -> None:
        first, _hint, error = await self.link()
        self.assertIsNone(error)
        self.assertIsNotNone(first)
        again, _hint, error = await self.link()
        self.assertIsNone(error)
        self.assertEqual(int(again.id), int(first.id))
        async with self.Session() as session:
            shops = await session.scalar(
                select(func.count()).select_from(ResellerProfile).where(ResellerProfile.pg_admin_username == self.PG_ADMIN)
            )
            stored = await session.get(ResellerProfile, int(first.id))
        self.assertEqual(shops, 1)
        self.assertEqual((stored.web_username, stored.is_active), (self.PG_ADMIN, True))


if __name__ == "__main__":
    unittest.main()
