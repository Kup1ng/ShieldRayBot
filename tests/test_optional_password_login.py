"""Optional password on the reseller edit form and the login session clear."""

from __future__ import annotations

import inspect
import unittest
from pathlib import Path
from types import SimpleNamespace

from app.services.resellers import make_reseller, setup_is_complete


class OptionalPasswordUiTests(unittest.TestCase):

    def test_reseller_edit_has_optional_password(self):
        src = Path("app/web/templates/_reseller_edit_body.html").read_text(encoding="utf-8")
        self.assertIn('name="web_password"', src)
        self.assertIn("خالی = حفظ رمز فعلی", src)
        # Must not force required on edit
        block = src.split('name="web_password"', 1)[1].split("</label>", 1)[0]
        self.assertNotIn("required", block)

    def test_reseller_edit_save_handles_password(self):
        src = Path("app/api/reseller_pages.py").read_text(encoding="utf-8")
        self.assertIn('form.get("web_password")', src)
        self.assertIn("validate_password_strength", src)

    def test_unauth_clears_session_cookie(self):
        src = Path("app/api/app.py").read_text(encoding="utf-8")
        self.assertIn('resp.delete_cookie("session", path="/")', src)
        self.assertIn("login.html", src)
        # Login with err must not blind-redirect
        self.assertIn("if not err:", src)


class SetupCompleteKeepHashTests(unittest.TestCase):
    def test_setup_complete_with_creds(self):
        p = SimpleNamespace(
            is_active=True,
            setup_completed_at="x",
            web_username="u",
            web_password_hash="h",
        )
        self.assertTrue(setup_is_complete(p))

    def test_make_reseller_setup_uses_existing_hash(self):
        src = inspect.getsource(make_reseller)
        self.assertIn("web_password_hash or profile.web_password_hash", src)


if __name__ == "__main__":
    unittest.main()
