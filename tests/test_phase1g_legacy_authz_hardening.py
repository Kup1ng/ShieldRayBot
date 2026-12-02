"""Phase 1G — final legacy authorization hardening.

A. bare role=admin cannot obtain platform shop scope
B. bare BotUser.role=admin cannot become Owner
C. sessions that claim a removed role (principal / pg_staff) fail closed on require_staff
D. sibling shops remain isolated
E. explicit Owner still works
F. legitimate shop feature allow (SAFE LEGACY can_shop) still works
H. shop_scope platform privileges require explicit Owner (not role alone)
"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from itsdangerous import URLSafeTimedSerializer
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bot.auth import is_bot_owner, is_platform_admin as is_bot_platform_admin
from app.db import Base
import app.db.models  # noqa: F401
from app.db.models import BotUser, Role
from app.services.authz import (
    PrincipalKind,
    authz_from_staff,
    can_shop,
)
from app.services.platform_identity import (
    is_explicit_owner_staff,
    is_web_platform_admin,
)
from app.services.shop_scope import (
    ShopScopeError,
    assert_bot_user_in_scope,
    assert_order_in_scope,
    is_platform_admin,
    resolve_shop_scope_id,
    shop_owner_id,
)
from tests.pgtest import pg_engine


class BareAdminScopeTests(unittest.TestCase):
    """A / H — role=admin alone is not platform authority."""

    def test_a_bare_admin_is_not_the_owner(self) -> None:
        staff = {"role": "admin", "username": "legacy"}
        ctx = authz_from_staff(staff)
        self.assertIsNot(ctx.kind, PrincipalKind.OWNER)
        self.assertFalse(is_explicit_owner_staff(staff))
        self.assertFalse(is_platform_admin(staff))
        self.assertIsNone(shop_owner_id(staff))
        with self.assertRaises(ShopScopeError):
            resolve_shop_scope_id(staff)
        with self.assertRaises(ShopScopeError):
            assert_order_in_scope(staff, SimpleNamespace(reseller_id=None))
        with self.assertRaises(ShopScopeError):
            assert_bot_user_in_scope(staff, SimpleNamespace(reseller_id=None))

    def test_a_web_platform_admin_label_is_safe_legacy(self) -> None:
        # Identity label only — must not equal shop_scope platform privilege.
        self.assertTrue(is_web_platform_admin({"role": "admin"}))
        self.assertFalse(is_platform_admin({"role": "admin"}))

    def test_h_bare_admin_cannot_bypass_tenant_assert(self) -> None:
        bare = {"role": "admin"}
        with self.assertRaises(ShopScopeError):
            assert_bot_user_in_scope(bare, SimpleNamespace(reseller_id=10))


class ExplicitOwnerWorksTests(unittest.TestCase):
    """E — the explicit Owner retains platform shop privileges."""

    def test_e_explicit_owner_platform_shop(self) -> None:
        staff = {"role": "admin", "web_owner": True, "username": "owner"}
        self.assertTrue(is_platform_admin(staff))
        self.assertTrue(is_explicit_owner_staff(staff))
        self.assertIs(authz_from_staff(staff).kind, PrincipalKind.OWNER)
        self.assertIsNone(shop_owner_id(staff))
        self.assertIsNone(resolve_shop_scope_id(staff))
        assert_bot_user_in_scope(staff, SimpleNamespace(reseller_id=None))
        with self.assertRaises(ShopScopeError):
            assert_bot_user_in_scope(staff, SimpleNamespace(reseller_id=99))


class StickyBotAdminOwnerTests(unittest.TestCase):
    """B — sticky BotUser.role=admin is not Owner without ADMIN_IDS."""

    def test_b_sticky_role_admin_not_owner(self) -> None:
        user = BotUser(
            telegram_id=900001,
            role=Role.ADMIN.value,
            referral_code="sticky1",
            wallet_balance=0,
        )
        # Legacy shop/platform-admin candidate label may still be true...
        self.assertTrue(is_bot_platform_admin(user))
        # ...but the Owner gate requires ADMIN_IDS membership.
        with patch(
            "app.config.get_settings",
            return_value=SimpleNamespace(admin_ids=set()),
        ):
            self.assertFalse(is_bot_owner(user, is_reseller_bot=False))

    def test_b_admin_ids_owner_works(self) -> None:
        user = BotUser(
            telegram_id=4242,
            role=Role.USER.value,
            referral_code="aid1",
            wallet_balance=0,
        )
        with patch(
            "app.config.get_settings",
            return_value=SimpleNamespace(admin_ids={4242}),
        ):
            self.assertTrue(is_bot_owner(user, is_reseller_bot=False))


class RemovedRoleSessionTests(unittest.IsolatedAsyncioTestCase):
    """C — a signed session that claims a removed role never reaches the panel."""

    async def _get_home_widgets(self, claims: dict) -> httpx.Response:
        from app.api import app as api

        engine = pg_engine()
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        signer = URLSafeTimedSerializer("test-web-secret", salt="pgclock-session")
        try:
            with (
                TemporaryDirectory() as directory,
                patch.object(api, "DATA_DIR", Path(directory)),
                patch.object(api, "SessionLocal", sessions),
                patch.object(api, "is_setup_complete", return_value=True),
                patch.object(api, "ensure_web_secret", return_value="test-web-secret"),
                patch.object(api, "admin_session_version", return_value="test-version"),
                patch("app.services.ssl_certs.ensure_dirs"),
            ):
                app = api.create_api_app()
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://test"
                ) as browser:
                    browser.cookies.set("session", signer.dumps(claims))
                    return await browser.get("/api/panel/home/widgets")
        finally:
            await engine.dispose()

    async def test_c_removed_role_cookies_are_sent_to_login(self) -> None:
        for role in ("principal", "pg_staff"):
            response = await self._get_home_widgets(
                {
                    "role": role,
                    "username": "ghost",
                    "sv": "test-version",
                    "web_owner": True,
                    "pg_permissions": ["pg_overview"],
                }
            )
            self.assertEqual(response.status_code, 303, role)
            self.assertEqual(response.headers["location"], "/login", role)

    async def test_c_shop_cookie_cannot_claim_owner(self) -> None:
        # No shop profile exists for this id, so the claim cannot be honoured.
        response = await self._get_home_widgets(
            {"role": "reseller", "bot_user_id": 555, "web_owner": True}
        )
        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers["location"].startswith("/login"))


class SiblingIsolationTests(unittest.TestCase):
    """D — sibling shops remain isolated."""

    def test_d_sibling_isolation(self) -> None:
        staff_a = {"role": "reseller", "bot_user_id": 10}
        staff_b = {"role": "reseller", "bot_user_id": 20}
        with self.assertRaises(ShopScopeError):
            assert_bot_user_in_scope(staff_a, SimpleNamespace(reseller_id=20))
        with self.assertRaises(ShopScopeError):
            assert_bot_user_in_scope(staff_b, SimpleNamespace(reseller_id=10))
        assert_bot_user_in_scope(staff_a, SimpleNamespace(reseller_id=10))
        assert_bot_user_in_scope(staff_b, SimpleNamespace(reseller_id=20))


class SafeLegacyShopFeatureTests(unittest.TestCase):
    """F — harmless shop feature allow for role=admin remains (SAFE LEGACY)."""

    def test_f_can_shop_admin_feature_allow(self) -> None:
        ctx = authz_from_staff({"role": "admin"})
        self.assertTrue(can_shop(ctx, "orders"))
        self.assertTrue(can_shop(ctx, "plans"))
        # Must still not imply Owner / platform shop_scope.
        self.assertIsNot(ctx.kind, PrincipalKind.OWNER)
        self.assertFalse(is_platform_admin({"role": "admin"}))


if __name__ == "__main__":
    unittest.main()
