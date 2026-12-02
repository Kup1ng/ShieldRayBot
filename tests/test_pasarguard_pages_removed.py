"""The web panel has no PasarGuard management pages: only the owner's panel connection entry is left.

PasarGuard staff and principal web logins are gone, so they no longer sign in, and a session
cookie issued for them before is turned away: it is never upgraded to the owner or to a shop.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import httpx
from itsdangerous import URLSafeTimedSerializer
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api import app as app_module
from app.db import Base
from app.db.models import BotUser, ResellerProfile
from app.services.setup_wizard import ensure_web_secret
from app.services.web_auth import hash_password
from tests.pgtest import pg_engine

SESSION_VERSION = "session-version"
OWNER_SESSION = {
    "role": "admin", "sv": SESSION_VERSION, "web_owner": True,
}
PG_STAFF_SESSION = {"role": "pg_staff", "username": "pgadmin", "pg_permissions": ["pg_users", "pg_overview"]}
PRINCIPAL_SESSION = {"role": "principal", "username": "level1", "web_identity_id": 1, "pg_permissions": ["pg_users"]}
# Old cookies that also carry every field the removed hierarchy used to grant authority with.
GRANDIOSE_PRINCIPAL_SESSION = {
    **PRINCIPAL_SESSION, "web_owner": True, "org_principal_id": 1, "org_depth": 0, "org_parent_id": None,
    "org_status": "active", "org_visible_principal_ids": [1], "bot_user_id": 7, "permissions": ["dashboard"],
}
GRANDIOSE_PG_STAFF_SESSION = {
    **PG_STAFF_SESSION, "web_owner": True, "pg_is_owner": True, "pg_staff_id": 1, "permissions": ["dashboard"],
}
STAFF_PASSWORD = "Staff-Password-123"
SHOP_USER_ID = 7
SHOP_PASSWORD_HASH = hash_password(STAFF_PASSWORD)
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
            session.add(BotUser(id=SHOP_USER_ID, telegram_id=707, referral_code="shop7", role="reseller"))
            await session.flush()
            session.add(ResellerProfile(
                user_id=SHOP_USER_ID, web_username="shop7", web_password_hash=SHOP_PASSWORD_HASH,
                setup_completed_at=datetime.now(timezone.utc), is_active=True, web_permissions="dashboard",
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
        for payload in (PG_STAFF_SESSION, PRINCIPAL_SESSION, GRANDIOSE_PRINCIPAL_SESSION, GRANDIOSE_PG_STAFF_SESSION):
            for path in ("/home", "/api/panel/session", "/security"):
                response = await self.client.get(path, headers=self.headers(payload))
                self.assertEqual(response.status_code, 303, (payload["role"], path))
                self.assertTrue(response.headers["location"].startswith("/login"), (payload["role"], path))
                self.assertIn('session=""', response.headers.get("set-cookie", ""), (payload["role"], path))

    async def test_the_removed_role_never_reaches_an_owner_only_page(self) -> None:
        for payload in (GRANDIOSE_PRINCIPAL_SESSION, GRANDIOSE_PG_STAFF_SESSION):
            for path in ("/resellers", "/api/panel/resellers", "/settings", "/api/panel/resellers/applications"):
                response = await self.client.get(path, headers=self.headers(payload))
                self.assertEqual(response.status_code, 303, (payload["role"], path))
                self.assertTrue(response.headers["location"].startswith("/login"), (payload["role"], path))

    async def test_a_shop_cookie_claiming_the_owner_marker_is_still_only_a_shop(self) -> None:
        cookie_payload = {
            "role": "reseller", "bot_user_id": SHOP_USER_ID, "username": "shop7", "web_owner": True,
            "org_principal_id": 1, "org_depth": 0, "org_parent_id": None, "org_status": "active",
            "pv": SHOP_PASSWORD_HASH[:24], "permissions": ["dashboard"],
        }
        response = await self.client.get("/api/panel/session", headers=self.headers(cookie_payload))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["is_owner"])
        self.assertEqual(response.json()["staff"]["kind"], "reseller")
        for path in ("/resellers", "/api/panel/resellers"):
            owner_only = await self.client.get(path, headers=self.headers(cookie_payload))
            self.assertIn(owner_only.status_code, {303, 403}, path)

    async def test_pasarguard_staff_credentials_no_longer_open_a_session(self) -> None:
        form = {"username": "pgadmin", "password": STAFF_PASSWORD}
        # The React form posts as a panel fetch and reads the refusal as JSON; a plain post is sent back to /login.
        panel = await self.client.post("/login", headers={**self.headers(), "x-panel-fetch": "1"}, data=form)
        self.assertEqual(panel.status_code, 400)
        self.assertFalse(panel.json()["ok"])
        plain = await self.client.post("/login", headers=self.headers(), data=form)
        self.assertEqual(plain.status_code, 303)
        self.assertTrue(plain.headers["location"].startswith("/login?err="))
        for response in (panel, plain):
            self.assertNotIn("session=", response.headers.get("set-cookie", "").replace('session=""', ""))


if __name__ == "__main__":
    unittest.main()
