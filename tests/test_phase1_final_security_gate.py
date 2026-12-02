"""Phase 1 FINAL SECURITY GATE — Owner identity / bot Owner gate / removed roles."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.bot.auth import is_bot_owner, owner_bot_staff
from app.db.models import BotUser, Role
from app.services.authz import (
    PrincipalKind,
    authz_from_staff,
    is_platform_admin,
)
from app.services.platform_identity import is_explicit_owner_staff


class OwnerIdentityTests(unittest.TestCase):
    def test_a_role_admin_alone_is_not_the_owner(self) -> None:
        staff = {"role": "admin", "username": "legacy"}
        ctx = authz_from_staff(staff)
        self.assertTrue(is_platform_admin(ctx))  # legacy shop label
        self.assertIs(ctx.kind, PrincipalKind.PLATFORM_ADMIN)
        self.assertFalse(is_explicit_owner_staff(staff))

    def test_b_explicit_owner_marker_makes_the_owner(self) -> None:
        staff = {"role": "admin", "web_owner": True, "username": "owner"}
        ctx = authz_from_staff(staff)
        self.assertIs(ctx.kind, PrincipalKind.OWNER)
        self.assertTrue(is_explicit_owner_staff(staff))

    def test_c_bot_owner_staff_is_the_same_owner_as_the_web_owner(self) -> None:
        bot_user = BotUser(
            id=5,
            telegram_id=111001,
            role=Role.ADMIN.value,
            referral_code="own1",
            wallet_balance=0,
        )
        with patch(
            "app.config.get_settings",
            return_value=SimpleNamespace(admin_ids={111001}),
        ):
            self.assertTrue(is_bot_owner(bot_user, is_reseller_bot=False))
            staff = owner_bot_staff(bot_user, is_reseller_bot=False)
        self.assertIsNotNone(staff)
        self.assertTrue(is_explicit_owner_staff(staff))
        self.assertIs(authz_from_staff(staff).kind, PrincipalKind.OWNER)

    def test_g_missing_owner_marker_denies(self) -> None:
        self.assertFalse(is_explicit_owner_staff({"role": "admin"}))
        self.assertFalse(is_explicit_owner_staff({"role": "admin", "web_owner": "yes"}))
        self.assertIsNot(authz_from_staff({"role": "admin"}).kind, PrincipalKind.OWNER)

    def test_removed_roles_are_never_the_owner(self) -> None:
        for role in ("pg_staff", "principal"):
            staff = {"role": role, "web_owner": True, "pg_admin_username": "someone"}
            self.assertFalse(is_explicit_owner_staff(staff), role)
            ctx = authz_from_staff(staff)
            self.assertIs(ctx.kind, PrincipalKind.UNKNOWN, role)
            self.assertFalse(is_platform_admin(ctx), role)

    def test_l_pg_role_names_irrelevant(self) -> None:
        for name in ("Operator", "admin", "RoleX"):
            staff = {
                "role": "reseller",
                "bot_user_id": 10,
                "pg_role_name": name,
            }
            ctx = authz_from_staff(staff)
            self.assertIsNot(ctx.kind, PrincipalKind.OWNER)
            self.assertFalse(is_explicit_owner_staff(staff))


class BotOwnerGateTests(unittest.TestCase):
    def test_d_non_owner_callback_denied(self) -> None:
        user = BotUser(
            telegram_id=222,
            role=Role.USER.value,
            referral_code="u222",
            wallet_balance=0,
        )
        with patch(
            "app.config.get_settings",
            return_value=SimpleNamespace(admin_ids={111001}),
        ):
            self.assertFalse(is_bot_owner(user, is_reseller_bot=False))

    def test_sticky_admin_role_without_admin_id_is_not_owner(self) -> None:
        user = BotUser(
            telegram_id=444,
            role=Role.ADMIN.value,
            referral_code="u444",
            wallet_balance=0,
        )
        with patch(
            "app.config.get_settings",
            return_value=SimpleNamespace(admin_ids={111001}),
        ):
            self.assertFalse(is_bot_owner(user, is_reseller_bot=False))
            self.assertIsNone(owner_bot_staff(user, is_reseller_bot=False))

    def test_e_shop_bot_denied(self) -> None:
        user = BotUser(
            telegram_id=333,
            role=Role.ADMIN.value,
            referral_code="u333",
            wallet_balance=0,
        )
        with patch(
            "app.config.get_settings",
            return_value=SimpleNamespace(admin_ids={333}),
        ):
            self.assertFalse(is_bot_owner(user, is_reseller_bot=True))
            self.assertIsNone(owner_bot_staff(user, is_reseller_bot=True))

    def test_f_backup_gate_uses_owner_middleware(self) -> None:
        src = open("app/bot/__init__.py", encoding="utf-8").read()
        self.assertIn("_RequireBotOwner", src)
        self.assertIn("admin_backup.router", src)
        self.assertIn("owner_gate", src)


class RequireAdminSourceContract(unittest.TestCase):
    def test_require_admin_checks_explicit_owner(self) -> None:
        src = open("app/api/app.py", encoding="utf-8").read()
        fn = src[src.find("async def require_admin") : src.find("def require_perm")]
        self.assertIn("is_explicit_owner_staff", fn)
        self.assertIn("web_owner", src[src.find('if role == "admin":') :])


if __name__ == "__main__":
    unittest.main()
