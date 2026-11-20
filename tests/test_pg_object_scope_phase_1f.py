"""Phase 1F — PasarGuard object scope isolation."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, MagicMock

from app.services.pg_object_scope import (
    assert_owned_host,
    assert_owned_node,
    pg_object_in_staff_scope,
)
from app.services.plans_catalog import (
    groups_allowed_for_staff,
    template_allowed_for_staff,
)


class PgObjectScopePureTests(unittest.TestCase):
    def test_a_principal_a_cannot_see_b_host(self) -> None:
        staff_a = {
            "pg_admin_username": "admin_a",
            "pg_is_owner": False,
            "role": "reseller",
            "bot_user_id": 10,
        }
        foreign = {"id": 99, "admin": {"username": "admin_b"}}
        self.assertFalse(pg_object_in_staff_scope(foreign, staff_a))

    def test_b_cannot_modify_foreign_node_by_id(self) -> None:
        staff = {
            "pg_admin_username": "admin_a",
            "pg_is_owner": False,
            "role": "reseller",
            "bot_user_id": 10,
        }
        foreign = {"id": 5, "owner_username": "admin_b"}
        self.assertFalse(pg_object_in_staff_scope(foreign, staff))

    def test_c_missing_allow_list_deny_non_owner(self) -> None:
        # Hybrid limited / untrusted: missing allow-list ≠ unrestricted
        hybrid = {"role": "admin", "pg_is_owner": False, "pg_access": {}}
        self.assertFalse(template_allowed_for_staff(hybrid, 1))
        self.assertFalse(groups_allowed_for_staff(hybrid, [1]))
        # pg_staff without credentials
        staff = {"role": "pg_staff", "pg_access": {}, "pg_credentials_ready": False}
        self.assertFalse(template_allowed_for_staff(staff, 1))
        # Invalid allow-list payload → empty deny
        bad = {
            "role": "reseller",
            "bot_user_id": 3,
            "pg_access": {"allowed_template_ids": "not-a-list"},
        }
        self.assertFalse(template_allowed_for_staff(bad, 1))

    def test_d_unknown_ownership_deny(self) -> None:
        staff = {
            "pg_admin_username": "admin_a",
            "pg_is_owner": False,
            "role": "reseller",
            "bot_user_id": 10,
        }
        opaque = {"id": 7}  # no owner field, no list proof
        self.assertFalse(pg_object_in_staff_scope(opaque, staff))
        self.assertFalse(pg_object_in_staff_scope(opaque, staff, listed_ids=set()))
        # Proven via own-client list
        self.assertTrue(pg_object_in_staff_scope(opaque, staff, listed_ids={7}))

    def test_j_role_names_irrelevant(self) -> None:
        for name in ("Operator", "admin", "RoleX", "whatever"):
            staff = {
                "role": "reseller",
                "bot_user_id": 10,
                "pg_admin_username": "alice",
                "pg_is_owner": False,
                "pg_role_name": name,
            }
            own = {"id": 1, "admin": {"username": "alice"}}
            other = {"id": 2, "admin": {"username": "bob"}}
            self.assertTrue(pg_object_in_staff_scope(own, staff))
            self.assertFalse(pg_object_in_staff_scope(other, staff))

    def test_k_same_pg_role_isolated(self) -> None:
        a = {
            "role": "reseller",
            "bot_user_id": 10,
            "pg_admin_username": "alice",
            "pg_is_owner": False,
            "pg_role_name": "RoleX",
        }
        b = {
            "role": "reseller",
            "bot_user_id": 20,
            "pg_admin_username": "bob",
            "pg_is_owner": False,
            "pg_role_name": "RoleX",
        }
        ha = {"id": 1, "admin": {"username": "alice"}}
        hb = {"id": 2, "admin": {"username": "bob"}}
        self.assertTrue(pg_object_in_staff_scope(ha, a))
        self.assertFalse(pg_object_in_staff_scope(hb, a))
        self.assertTrue(pg_object_in_staff_scope(hb, b))

    def test_l_owner_platform_compatible(self) -> None:
        owner = {"role": "admin", "pg_is_owner": True, "pg_admin_username": "root"}
        self.assertTrue(pg_object_in_staff_scope({"id": 1}, owner))
        self.assertTrue(template_allowed_for_staff(owner, 999))
        self.assertTrue(groups_allowed_for_staff(owner, [1, 2, 3]))

    def test_m_unknown_not_platform(self) -> None:
        # Opaque object must not be treated as Owner/platform for limited staff
        limited = {"role": "admin", "pg_is_owner": False, "pg_admin_username": "lim"}
        self.assertFalse(pg_object_in_staff_scope({"id": 1}, limited))


class AssertOwnedHostNodeTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_id_tamper_host_denied(self) -> None:
        staff = {
            "role": "reseller",
            "bot_user_id": 10,
            "pg_admin_username": "admin_a",
            "pg_is_owner": False,
        }
        pg = MagicMock()
        pg.get_host = AsyncMock(
            return_value={"id": 99, "admin": {"username": "admin_b"}}
        )
        pg.get_hosts = AsyncMock(return_value=[{"id": 1, "admin": {"username": "admin_a"}}])
        got = await assert_owned_host(pg, staff, 99)
        self.assertIsNone(got)

    async def test_b_id_tamper_node_denied(self) -> None:
        staff = {
            "role": "reseller",
            "bot_user_id": 10,
            "pg_admin_username": "admin_a",
            "pg_is_owner": False,
        }
        pg = MagicMock()
        pg.get_node = AsyncMock(return_value={"id": 5, "owner_username": "admin_b"})
        pg.get_nodes = AsyncMock(return_value=[])
        got = await assert_owned_node(pg, staff, 5)
        self.assertIsNone(got)

    async def test_own_host_via_list_proof(self) -> None:
        staff = {
            "role": "reseller",
            "bot_user_id": 10,
            "pg_admin_username": "admin_a",
            "pg_is_owner": False,
        }
        pg = MagicMock()
        pg.get_host = AsyncMock(return_value={"id": 3})  # no owner field
        pg.get_hosts = AsyncMock(return_value=[{"id": 3}, {"id": 4}])
        got = await assert_owned_host(pg, staff, 3)
        self.assertEqual(got["id"], 3)

    async def test_l_owner_gets_host(self) -> None:
        staff = {"role": "admin", "pg_is_owner": True}
        pg = MagicMock()
        pg.get_host = AsyncMock(return_value={"id": 8})
        got = await assert_owned_host(pg, staff, 8)
        self.assertEqual(got["id"], 8)
        pg.get_hosts.assert_not_called()


class ResellerAllowListCompatTests(unittest.TestCase):
    def test_reseller_with_credentials_none_allow_list_ok(self) -> None:
        staff = {
            "role": "reseller",
            "bot_user_id": 3,
            "pg_access": {},
            "pg_credentials_ready": True,
        }
        self.assertTrue(template_allowed_for_staff(staff, 9))
        self.assertTrue(groups_allowed_for_staff(staff, [1]))


if __name__ == "__main__":
    unittest.main()
