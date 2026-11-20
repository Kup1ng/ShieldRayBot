"""The sidebar identity label and the /home router know the Owner, shops and nothing else."""

from __future__ import annotations

import unittest

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from app.services.identity_chrome import resolve_staff_home, staff_identity

OWNER = {"role": "admin", "web_owner": True, "username": "owner"}
SHOP = {"role": "reseller", "bot_user_id": 7, "permissions": ["dashboard"]}
REMOVED_ROLE_SESSIONS = (
    {"role": "principal", "username": "old-principal", "bot_user_id": 7},
    {"role": "pg_staff", "username": "old-staff", "pg_admin_username": "old-staff"},
)


class StaffIdentityTests(unittest.TestCase):
    def test_owner_is_labelled_malik(self) -> None:
        self.assertEqual(staff_identity(OWNER), {"kind": "owner", "label": "مالک"})

    def test_a_bare_admin_role_is_not_the_owner(self) -> None:
        self.assertEqual(staff_identity({"role": "admin", "username": "legacy"}), {"kind": "admin_label", "label": "ادمین"})

    def test_a_shop_keeps_the_commercial_label(self) -> None:
        self.assertEqual(staff_identity(SHOP), {"kind": "reseller", "label": "نماینده"})

    def test_removed_roles_and_missing_staff_have_no_identity(self) -> None:
        for staff in (*REMOVED_ROLE_SESSIONS, None, {}):
            self.assertEqual(staff_identity(staff), {"kind": None, "label": None}, staff)


class ResolveStaffHomeTests(unittest.TestCase):
    def test_owner_home(self) -> None:
        self.assertEqual(resolve_staff_home(OWNER), ("template", "home.html"))

    def test_shop_home(self) -> None:
        self.assertEqual(resolve_staff_home(SHOP), ("template", "reseller_home.html"))

    def test_signed_out_goes_to_login(self) -> None:
        self.assertEqual(resolve_staff_home(None), ("redirect", "/login"))

    def test_removed_roles_never_get_a_home_template(self) -> None:
        for staff in REMOVED_ROLE_SESSIONS:
            self.assertEqual(resolve_staff_home(staff), ("redirect", "/security"), staff)


class HomeRoutingHttpTests(unittest.IsolatedAsyncioTestCase):
    async def _hit_home(self, staff: dict):
        from app.api.home_pages import register_home_pages

        def render(request, name, context=None, status_code=200):
            return HTMLResponse(name, status_code=status_code)

        app = FastAPI()

        async def require_staff():
            return staff

        async def require_admin():
            raise HTTPException(status_code=403)

        async def get_db():
            yield None

        register_home_pages(app, render=render, require_admin=require_admin, require_staff=require_staff, get_db=get_db)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get("/home", follow_redirects=False)

    async def test_removed_role_sessions_are_sent_to_security_not_home(self) -> None:
        for staff in REMOVED_ROLE_SESSIONS:
            resp = await self._hit_home(staff)
            self.assertEqual(resp.status_code, 303, staff)
            self.assertEqual(resp.headers.get("location"), "/security", staff)


if __name__ == "__main__":
    unittest.main()
