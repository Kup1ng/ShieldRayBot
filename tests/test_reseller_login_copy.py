"""Shops sign in with a web account the Owner creates, not with a PasarGuard admin of their own."""

from __future__ import annotations

import unittest

from app.services.platform_identity import identity_help_fa

OLD_PASARGUARD_LOGIN = ("همان یوزر پاسارگارد", "همان رمز پاسارگارد", "یوزر/رمز پاسارگارد", "نام پاسارگارد بماند")


class ResellerLoginCopyTests(unittest.TestCase):
    def test_the_shop_identity_help_describes_the_owner_made_web_account(self) -> None:
        lines = " ".join(identity_help_fa("reseller")["lines"])
        self.assertIn("از پاسارگارد جداست", lines)
        for phrase in OLD_PASARGUARD_LOGIN + ("پنل پاسارگارد خودتان",):
            self.assertNotIn(phrase, lines)


if __name__ == "__main__":
    unittest.main()
