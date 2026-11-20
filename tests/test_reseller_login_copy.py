"""Shops sign in with a web account the Owner creates, not with a PasarGuard admin of their own."""

from __future__ import annotations

import unittest

from starlette.requests import Request

from app.api.app import templates
from app.services.platform_identity import identity_help_fa

OLD_PASARGUARD_LOGIN = ("همان یوزر پاسارگارد", "همان رمز پاسارگارد", "یوزر/رمز پاسارگارد", "نام پاسارگارد بماند")


def _login_error_page() -> str:
    scope = {"type": "http", "method": "POST", "path": "/login", "query_string": b"", "headers": []}
    context = {"request": Request(scope), "error": "نام کاربری یا رمز عبور اشتباه است.", "username": "shop"}
    return templates.get_template("login.html").render(context)


class ResellerLoginCopyTests(unittest.TestCase):
    def test_the_login_error_page_does_not_send_shops_to_a_pasarguard_account(self) -> None:
        page = _login_error_page()
        self.assertIn("نام کاربری یا رمز عبور اشتباه است.", page)
        for phrase in OLD_PASARGUARD_LOGIN:
            self.assertNotIn(phrase, page)

    def test_the_shop_identity_help_describes_the_owner_made_web_account(self) -> None:
        lines = " ".join(identity_help_fa("reseller")["lines"])
        self.assertIn("از پاسارگارد جداست", lines)
        for phrase in OLD_PASARGUARD_LOGIN + ("پنل پاسارگارد خودتان",):
            self.assertNotIn(phrase, lines)


if __name__ == "__main__":
    unittest.main()
