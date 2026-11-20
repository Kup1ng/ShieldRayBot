"""New PasarGuard admins always carry a valid non-owner role when the panel defines roles.

Recent PasarGuard rejects ``POST /api/admin`` without ``role_id``.
"""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock

from app.services.pg_admin_roles import (
    AdminRoleError,
    apply_admin_role,
    resolve_new_admin_role_id,
)

OWNER_ROLE = {"id": 1, "name": "owner", "is_owner": True}
SHOP_ROLE = {"id": 4, "name": "shop", "is_owner": False}
STAFF_ROLE = {"id": 7, "name": "staff", "is_owner": False}


class FakeRoleClient:
    def __init__(self, roles: list[dict] | Exception) -> None:
        self._roles = roles
        self.create_admin = AsyncMock(side_effect=self._create)

    async def get_admin_roles(self) -> list[dict]:
        if isinstance(self._roles, Exception):
            raise self._roles
        return list(self._roles)

    async def _create(self, payload: dict) -> dict:
        if self._roles and not isinstance(self._roles, Exception) and "role_id" not in payload:
            raise ValueError("role_id: field required")
        return {"username": payload["username"]}


class ResolveRoleTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_non_owner_role_is_used_when_none_is_requested(self) -> None:
        rid = await resolve_new_admin_role_id(FakeRoleClient([OWNER_ROLE, SHOP_ROLE]), None)
        self.assertEqual(rid, 4)

    async def test_several_roles_without_a_choice_refuse_instead_of_guessing(self) -> None:
        with self.assertRaises(AdminRoleError):
            await resolve_new_admin_role_id(FakeRoleClient([OWNER_ROLE, SHOP_ROLE, STAFF_ROLE]), None)

    async def test_owner_only_panel_refuses(self) -> None:
        with self.assertRaises(AdminRoleError):
            await resolve_new_admin_role_id(FakeRoleClient([OWNER_ROLE]), None)

    async def test_requested_owner_role_is_refused(self) -> None:
        with self.assertRaises(AdminRoleError):
            await resolve_new_admin_role_id(FakeRoleClient([OWNER_ROLE, SHOP_ROLE]), 1)

    async def test_requested_missing_role_is_refused(self) -> None:
        with self.assertRaises(AdminRoleError):
            await resolve_new_admin_role_id(FakeRoleClient([OWNER_ROLE, SHOP_ROLE]), 99)

    async def test_requested_valid_role_is_kept(self) -> None:
        rid = await resolve_new_admin_role_id(FakeRoleClient([OWNER_ROLE, SHOP_ROLE, STAFF_ROLE]), 7)
        self.assertEqual(rid, 7)

    async def test_panel_without_roles_keeps_the_legacy_payload(self) -> None:
        for client in (FakeRoleClient([]), FakeRoleClient(TimeoutError("slow"))):
            self.assertIsNone(await resolve_new_admin_role_id(client, None))
        payload: dict = {"username": "x"}
        apply_admin_role(payload, None)
        self.assertEqual(payload, {"username": "x", "is_sudo": False})

    async def test_hostile_role_ids_are_ignored(self) -> None:
        roles = [{"id": True, "is_owner": False}, {"id": "abc"}, {"id": -3}, SHOP_ROLE]
        self.assertEqual(await resolve_new_admin_role_id(FakeRoleClient(roles), None), 4)


if __name__ == "__main__":
    unittest.main()
