"""Regression suite for the 3.8.3 full-project security & correctness audit."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1]


class SafeFormatTests(unittest.TestCase):
    def test_simple_placeholders(self):
        from app.services.safe_format import safe_format

        self.assertEqual(safe_format("order #{order_id}", order_id=7), "order #7")
        self.assertEqual(
            safe_format("مبلغ {amount}", amount="۱۰۰ تومان"),
            "مبلغ ۱۰۰ تومان",
        )

    def test_blocks_attribute_traversal(self):
        from app.services.safe_format import looks_like_format_injection, safe_format

        evil = "{order_id.__class__.__mro__}"
        self.assertTrue(looks_like_format_injection(evil))
        # Must NOT evaluate attributes — leave the token intact
        self.assertEqual(safe_format(evil, order_id=1), evil)

    def test_delivery_uses_safe_format(self):
        src = (ROOT / "app/services/delivery.py").read_text(encoding="utf-8")
        # Catalog-backed renderer (wraps safe_format); never str.format on templates.
        self.assertIn("render_message_template", src)
        self.assertNotIn('.format(order_id=order.id)', src)
        self.assertNotIn("body.format(", src)


class SsrfProbeTests(unittest.TestCase):
    def test_ensure_api_base_requires_pasarguard_openapi(self):
        src = (ROOT / "app/services/pasarguard.py").read_text(encoding="utf-8")
        self.assertIn('"PasarGuard" in (r.text or "")', src)
        # Weak /api/system acceptance must be gone
        self.assertNotIn("r2.status_code in (200, 401, 403)", src)
        self.assertIn("follow_redirects=False", src)


class BillingTopupIdempotencyTests(unittest.IsolatedAsyncioTestCase):
    async def test_requires_idempotency_key(self):
        from app.services.billing import credit_topup

        with self.assertRaises(ValueError) as ctx:
            await credit_topup(AsyncMock(), 1, 5000, idempotency_key=None)
        self.assertIn("یکتا", str(ctx.exception))

    def test_web_form_rejects_empty_nonce(self):
        src = (ROOT / "app/api/reseller_pages.py").read_text(encoding="utf-8")
        self.assertIn("len(nonce) < 8", src)
        self.assertIn("فرم شارژ منقضی شده", src)


class PlaintextPasswordUpgradeTests(unittest.TestCase):
    def test_load_upgrades_plaintext(self):
        from app.services import web_auth as wa

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            auth = data_dir / "web_admin.json"
            auth.write_text(
                '{"username":"admin","password":"Str0ng!Pass9","token":"abc"}',
                encoding="utf-8",
            )
            with (
                patch.object(wa, "AUTH_FILE", auth),
                patch.object(wa, "DATA_DIR", data_dir),
            ):
                creds = wa.load_web_admin()
                self.assertTrue(wa._is_bcrypt_hash(creds["password"]))
                # Re-read file — must be bcrypt, never leftover plaintext
                stored = auth.read_text(encoding="utf-8")
                self.assertIn("$2b$", stored)
                self.assertNotIn("Str0ng!Pass9", stored)
                self.assertTrue(wa.pwd_context.verify("Str0ng!Pass9", creds["password"]))
                self.assertTrue(wa.verify_web_admin("admin", "Str0ng!Pass9"))


class SessionCookieHardeningTests(unittest.TestCase):
    def test_login_cookie_keeps_samesite_lax(self):
        """lax preserves gateway/top-level return navigations; CSRF is Origin/Referer."""
        src = (ROOT / "app/api/app.py").read_text(encoding="utf-8")
        login_chunk = src[src.find("resp.set_cookie") : src.find('@app.post("/logout")')]
        self.assertIn('samesite="lax"', login_chunk)
        self.assertNotIn('samesite="strict"', login_chunk)

    def test_logout_post_exists(self):
        src = (ROOT / "app/api/app.py").read_text(encoding="utf-8")
        self.assertIn('@app.post("/logout")', src)
        html = (ROOT / "app/web/templates/base.html").read_text(encoding="utf-8")
        self.assertIn('action="/logout"', html)
        self.assertIn('method="post"', html)


class SyntheticIdCollisionTests(unittest.TestCase):
    def test_salt_disambiguates(self):
        from app.services.resellers import _synthetic_telegram_id

        a = _synthetic_telegram_id("alice")
        b = _synthetic_telegram_id("alice", salt=1)
        self.assertNotEqual(a, b)
        self.assertLess(a, 0)
        self.assertLess(b, 0)


class OwnerBypassGuardsStillHold(unittest.TestCase):
    def test_orders_still_fail_closed_on_set_owner(self):
        src = (ROOT / "app/services/orders.py").read_text(encoding="utf-8")
        self.assertIn("مالکیت قابل تنظیم نیست", src)
        self.assertIn("delete_user_by_id", src)
        self.assertIn("assert_provision_create", src)
        self.assertIn("get_pg_for_reseller", src)


class Version383Tests(unittest.TestCase):
    def test_version(self):
        from app.version import __version__
        from app.services.updates import is_same_or_newer

        self.assertTrue(is_same_or_newer(__version__, "0.1.0"))
        self.assertEqual((ROOT / "VERSION").read_text(encoding="utf-8").strip(), __version__)


if __name__ == "__main__":
    unittest.main()
