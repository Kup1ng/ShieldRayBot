"""An old session or bot identity that claims a removed role gets nothing: it is never upgraded."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from app.services.authz import (
    PrincipalKind,
    authorize_pg_action,
    authorize_pg_page,
    authorize_pg_user_action,
    authz_from_staff,
    can_pg_action,
    can_pg_page,
    can_pg_user_action,
    can_shop,
    principal_kind_from_role,
    shop_feature_allowed,
    shop_menu_keys,
)
from app.services.bot_pg_identity import callback_carries_identity_tamper, resolve_bot_pg_family_identity
from app.services.platform_identity import bot_owner_staff, is_bot_owner, is_explicit_owner_staff
from app.services.resellers import FEATURE_PERMS
from app.services.shop_scope import ShopScopeError, is_platform_admin, require_shop_owner_id, shop_owner_id

EVERYTHING = {
    "permissions": [key for key, _ in FEATURE_PERMS],
    "pg_permissions": ["pg_users", "pg_nodes", "pg_hosts", "pg_admins", "pg_overview"],
    "pg_actions": {"users": {"read": True, "create": True, "delete": True}, "admins": {"create": True}},
    "pg_user_actions": {"read": True, "create": True, "delete": True},
    "pg_is_owner": True,
    "web_owner": True,
    "bot_user_id": 7,
    "reseller_profile_id": 3,
    "org_principal_id": 1,
    "org_depth": 0,
    "org_parent_id": None,
    "org_status": "active",
    "org_visible_principal_ids": [1],
    "pg_admin_username": "root",
    "pg_staff_id": 1,
}
REMOVED_ROLES = ("principal", "pg_staff", "Principal", " principal ", "owner", "operator", "")


def staff_with(role: str) -> dict:
    return {"role": role, "username": "old", **EVERYTHING}


class RemovedRoleAuthzTests(unittest.TestCase):
    def test_a_removed_role_is_an_unknown_kind_without_any_permission(self) -> None:
        for role in REMOVED_ROLES:
            ctx = authz_from_staff(staff_with(role))
            self.assertIs(ctx.kind, PrincipalKind.UNKNOWN, role)
            self.assertEqual(ctx.shop_permissions, frozenset(), role)
            self.assertEqual(ctx.pg_permissions, frozenset(), role)
            self.assertIsNone(ctx.shop_owner_id, role)
            for key, _label in FEATURE_PERMS:
                self.assertFalse(can_shop(ctx, key), (role, key))
            self.assertFalse(can_pg_page(ctx, "pg_users"), role)
            self.assertFalse(can_pg_action(ctx, "users", "read"), role)
            self.assertFalse(can_pg_user_action(ctx, "read"), role)

    def test_the_role_strings_map_to_nothing_but_admin_and_reseller(self) -> None:
        self.assertIs(principal_kind_from_role("principal"), PrincipalKind.UNKNOWN)
        self.assertIs(principal_kind_from_role("pg_staff"), PrincipalKind.UNKNOWN)
        self.assertIs(principal_kind_from_role("admin"), PrincipalKind.PLATFORM_ADMIN)
        self.assertIs(principal_kind_from_role("reseller"), PrincipalKind.RESELLER)

    def test_shop_features_and_menus_are_empty_for_a_removed_role(self) -> None:
        for role in ("principal", "pg_staff"):
            staff = staff_with(role)
            self.assertFalse(shop_feature_allowed(key="dashboard", staff=staff), role)
            self.assertEqual(shop_menu_keys(staff=staff), frozenset(), role)

    def test_the_pasarguard_gates_deny_everyone_but_the_owner(self) -> None:
        for role in ("principal", "pg_staff", "reseller"):
            staff = staff_with(role)
            self.assertFalse(authorize_pg_page(staff, "pg_users").allowed, role)
            self.assertFalse(authorize_pg_action(staff, "users", "read").allowed, role)
            self.assertFalse(authorize_pg_user_action(staff, "read").allowed, role)
        bare_admin = {"role": "admin", "pg_permissions": ["pg_users"], "pg_user_actions": {"read": True}}
        self.assertEqual(authorize_pg_user_action(bare_admin, "read").reason, "not_owner")

    def test_a_removed_role_is_never_the_owner_or_a_shop(self) -> None:
        for role in ("principal", "pg_staff"):
            staff = staff_with(role)
            self.assertFalse(is_explicit_owner_staff(staff), role)
            self.assertFalse(is_platform_admin(staff), role)
            self.assertIsNone(shop_owner_id(staff), role)
            with self.assertRaises(ShopScopeError):
                require_shop_owner_id(staff)


class OwnerMarkerTests(unittest.TestCase):
    def test_the_hierarchy_fields_no_longer_make_anyone_the_owner(self) -> None:
        legacy_owner_fields = {"org_principal_id": 1, "org_depth": 0, "org_parent_id": None, "org_status": "active"}
        self.assertFalse(is_explicit_owner_staff({"role": "admin", **legacy_owner_fields}))
        self.assertFalse(is_platform_admin({"role": "admin", **legacy_owner_fields}))
        self.assertFalse(is_explicit_owner_staff({"role": "reseller", "web_owner": True, "bot_user_id": 7}))
        self.assertTrue(is_explicit_owner_staff({"role": "admin", "web_owner": True}))

    def test_the_marker_must_be_exactly_true(self) -> None:
        for marker in ("true", 1, "1", "yes", None):
            self.assertFalse(is_explicit_owner_staff({"role": "admin", "web_owner": marker}), marker)

    def test_the_owner_kind_comes_only_from_the_marker(self) -> None:
        self.assertIs(authz_from_staff({"role": "admin", "web_owner": True}).kind, PrincipalKind.OWNER)
        self.assertIs(authz_from_staff({"role": "admin"}).kind, PrincipalKind.PLATFORM_ADMIN)
        reseller = authz_from_staff({"role": "reseller", "web_owner": True, "bot_user_id": 7})
        self.assertIs(reseller.kind, PrincipalKind.RESELLER)


class BotIdentityTests(unittest.TestCase):
    OWNER_TG = 4242

    def user(self, *, telegram_id: int, role: str = "user") -> SimpleNamespace:
        return SimpleNamespace(id=9, telegram_id=telegram_id, role=role, username="u")

    def test_only_an_admin_id_on_the_main_bot_is_the_owner(self) -> None:
        owner = self.user(telegram_id=self.OWNER_TG)
        self.assertTrue(is_bot_owner(owner, admin_ids={self.OWNER_TG}))
        self.assertFalse(is_bot_owner(owner, is_reseller_bot=True, admin_ids={self.OWNER_TG}))
        self.assertFalse(is_bot_owner(self.user(telegram_id=1, role="admin"), admin_ids={self.OWNER_TG}))
        self.assertFalse(is_bot_owner(self.user(telegram_id=1, role="principal"), admin_ids={self.OWNER_TG}))
        self.assertFalse(is_bot_owner(self.user(telegram_id=-5), admin_ids={-5}))
        self.assertFalse(is_bot_owner(None, admin_ids={self.OWNER_TG}))

    def test_the_owner_staff_dict_carries_the_marker_and_nothing_hierarchical(self) -> None:
        staff = bot_owner_staff(self.user(telegram_id=self.OWNER_TG))
        self.assertTrue(is_explicit_owner_staff(staff))
        self.assertFalse({key for key in staff if key.startswith("org_")})

    def test_callback_data_with_identity_fields_is_tampering(self) -> None:
        for data in (
            "adm:pg:u:5:principal_id=2",
            "adm:pg:u:5:web_owner:1",
            "adm:pg:u:5:parent_id=1",
            "adm:pg:u:5:depth=0",
            "adm:pg:u:5:pg_username=root",
        ):
            self.assertTrue(callback_carries_identity_tamper(data), data)
        self.assertFalse(callback_carries_identity_tamper("adm:pg:u:5"))
        self.assertFalse(callback_carries_identity_tamper(None))


class BotPgFamilyIdentityTests(unittest.IsolatedAsyncioTestCase):
    async def test_every_non_owner_is_denied_with_a_reason(self) -> None:
        stranger = SimpleNamespace(id=9, telegram_id=555, role="principal", username="x")
        self.assertEqual(
            await resolve_bot_pg_family_identity(db_user=None, is_reseller_bot=False, identity_tamper=False),
            "unauthenticated",
        )
        self.assertEqual(
            await resolve_bot_pg_family_identity(db_user=stranger, is_reseller_bot=False, identity_tamper=True),
            "identity_tamper",
        )
        self.assertEqual(
            await resolve_bot_pg_family_identity(db_user=stranger, is_reseller_bot=True, identity_tamper=False),
            "shop_bot_isolated",
        )
        self.assertEqual(
            await resolve_bot_pg_family_identity(db_user=stranger, is_reseller_bot=False, identity_tamper=False),
            "not_owner",
        )


if __name__ == "__main__":
    unittest.main()
