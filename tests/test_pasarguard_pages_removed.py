"""The web panel has no PasarGuard management pages: only the owner's panel connection entry is left.

PasarGuard staff and principal web logins existed only to open those pages, so they no longer
sign in, and a session cookie issued for them before is turned away.
"""

from __future__ import annotations

import unittest
from unittest.mock import patch

import httpx
from itsdangerous import URLSafeTimedSerializer
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api import app as app_module
from app.db import Base
from app.db.models import PgStaffAccess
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


if __name__ == "__main__":
    unittest.main()
