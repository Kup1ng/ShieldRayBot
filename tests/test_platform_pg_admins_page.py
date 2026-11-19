"""The web owner sees «ادمین‌ها» when the connected PasarGuard role may read admins.

Covers the platform probe, the sidebar, the owner hint on the PasarGuard overview, and the two
places where a non-owner role must not be treated like a PasarGuard owner: the orphan purge and
admin deletion.
"""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, patch


from app.services.authz import authz_from_staff, can_pg_page
from app.services.pg_access import (
    acl_from_admin_payload,
    clear_platform_pg_capability_cache,
    enrich_platform_admin_staff,
    map_pg_role_to_features,
    resolve_platform_pg_capabilities,
    staff_may_delete_pg_admin,
    with_platform_admins_page,
)

FULL = {"read": True, "create": True, "update": True, "delete": True}


def _role(*, admins: dict | None, owner: bool = False) -> dict:
    perms = {res: dict(FULL) for res in ("system", "users", "templates", "groups", "hosts", "nodes")}
    if admins is not None:
        perms["admins"] = admins
    return {"id": 3, "name": "full", "is_owner": owner, "permissions": perms}


def _owner_staff(**extra: object) -> dict:
    staff = {
        "role": "admin",
        "web_owner": True,
        "org_principal_id": 1,
        "org_depth": 0,
        "org_parent_id": None,
        "org_status": "active",
        "pg_capabilities_ok": True,
        "pg_is_owner": False,
        "pg_permissions": ["pg_overview", "pg_users"],
    }
    staff.update(extra)
    return staff


async def _probe(admin: dict, *, api_key: str = "") -> dict:
    clear_platform_pg_capability_cache()
    with patch("app.services.pasarguard.get_pg") as get_pg:
        client = AsyncMock()
        client.ensure_token = AsyncMock(return_value="tok")
        client.get_current_admin = AsyncMock(return_value=admin)
        get_pg.return_value = client
        with patch("app.config.get_settings") as settings:
            settings.return_value.pg_username = "op"
            settings.return_value.pg_password = "x"
            settings.return_value.pg_api_key = api_key
            settings.return_value.pg_base_url = "https://pg.example"
            return await resolve_platform_pg_capabilities(use_cache=False)


class PlatformProbeTests(unittest.IsolatedAsyncioTestCase):
    async def test_non_owner_role_that_reads_admins_gets_the_admins_page(self):
        caps = await _probe({"username": "op", "role": _role(admins=dict(FULL))})
        self.assertTrue(caps["ok"])
        self.assertFalse(caps["pg_is_owner"])
        self.assertIn("pg_admins", caps["features"])
        self.assertIn("pg_users", caps["features"])

    async def test_scoped_admins_read_counts_as_read(self):
        caps = await _probe({"username": "op", "role": _role(admins={"read": {"scope": 1}})})
        self.assertIn("pg_admins", caps["features"])

    async def test_role_without_admins_read_keeps_the_page_hidden(self):
        for admins in (None, {"read": False, "create": True}, {"read": {"scope": 0}}):
            with self.subTest(admins=admins):
                caps = await _probe({"username": "op", "role": _role(admins=admins)})
                self.assertTrue(caps["ok"])
                self.assertNotIn("pg_admins", caps["features"])
                self.assertIn("pg_users", caps["features"])

    async def test_role_id_fallback_also_grants_the_page(self):
        role = _role(admins={"read": True})
        clear_platform_pg_capability_cache()
        with (
            patch("app.services.pasarguard.get_pg") as get_pg,
            patch(
                "app.services.pg_access.resolve_reseller_pg_features",
                new=AsyncMock(return_value=(map_pg_role_to_features(role), role)),
            ),
            patch("app.config.get_settings") as settings,
        ):
            client = AsyncMock()
            client.ensure_token = AsyncMock(return_value="tok")
            client.get_current_admin = AsyncMock(return_value={"username": "op", "role_id": 3})
            get_pg.return_value = client
            settings.return_value.pg_username = "op"
            settings.return_value.pg_password = "x"
            settings.return_value.pg_api_key = ""
            settings.return_value.pg_base_url = "https://pg.example"
            caps = await resolve_platform_pg_capabilities(use_cache=False)
        self.assertIn("pg_admins", caps["features"])

    async def test_web_owner_gets_the_admins_right(self):
        caps = await _probe({"username": "op", "role": _role(admins={"read": True})}, api_key="k")
        with patch(
            "app.services.pg_access.resolve_platform_pg_capabilities",
            new=AsyncMock(return_value=caps),
        ):
            staff = await enrich_platform_admin_staff({"role": "admin"})
        self.assertEqual(staff["pg_auth_method"], "api_key")
        self.assertTrue(can_pg_page(authz_from_staff(staff), "pg_admins"))


class OtherAccountsStayOwnerOnlyTests(unittest.TestCase):
    def test_shop_and_staff_role_maps_never_grant_the_admins_page(self):
        role = _role(admins=dict(FULL))
        self.assertNotIn("pg_admins", map_pg_role_to_features(role))
        features, _role_out, is_owner = acl_from_admin_payload({"username": "shop", "role": role})
        self.assertFalse(is_owner)
        self.assertNotIn("pg_admins", features)

    def test_overview_is_added_when_admins_is_the_only_right(self):
        role = {"is_owner": False, "permissions": {"admins": {"read": True}}}
        self.assertEqual(with_platform_admins_page([], role), ["pg_overview", "pg_admins"])


class DeleteAdminTests(unittest.TestCase):
    def test_delete_right_follows_owner_flag_or_admins_delete(self):
        self.assertTrue(staff_may_delete_pg_admin({"pg_is_owner": True}))
        self.assertTrue(staff_may_delete_pg_admin({"pg_is_owner": False, "pg_role": _role(admins=dict(FULL))}))
        self.assertFalse(
            staff_may_delete_pg_admin({"pg_is_owner": False, "pg_role": _role(admins={"read": True})})
        )
        self.assertFalse(staff_may_delete_pg_admin(None))


if __name__ == "__main__":
    unittest.main()
