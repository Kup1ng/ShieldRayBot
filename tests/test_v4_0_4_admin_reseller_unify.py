"""v4.0.4 — login flash, delete FK cascade, admin↔reseller unify."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class LoginFlashFixTests(unittest.TestCase):
    def test_css_hides_flash_when_hidden(self):
        css = (ROOT / "app/web/static/panel.css").read_text(encoding="utf-8")
        self.assertIn(".flash[hidden]", css)
        self.assertIn("display: none !important", css)

    def test_login_restart_gate_strict(self):
        html = (ROOT / "app/web/templates/login.html").read_text(encoding="utf-8")
        self.assertIn("restarting') != '1'", html)
        self.assertIn("restarting') == '1'", html)


class DeleteCascadeSourceTests(unittest.TestCase):
    def test_delete_bot_user_clears_reseller_fks(self):
        src = (ROOT / "app/services/users.py").read_text(encoding="utf-8")
        fn = src[src.find("async def delete_bot_user") : src.find("def friendly_user_delete_error")]
        for needle in (
            "ResellerSetting",
            "ResellerBillingTransaction",
            "ResellerBillingRate",
            "owner_reseller_id",
            "PanelTicket",
            "TrialClaim",
        ):
            self.assertIn(needle, fn, needle)

    def test_friendly_fk_message(self):
        from app.services.users import friendly_user_delete_error

        msg = friendly_user_delete_error(
            Exception("FOREIGN KEY constraint failed (sqlite3.IntegrityError)")
        )
        self.assertIn("کلید خارجی", msg)
        self.assertNotIn("SQL:", msg)


class AdminResellerUnifySourceTests(unittest.TestCase):

    def test_version(self):
        from app.version import __version__
        from app.services.updates import is_same_or_newer

        self.assertTrue(is_same_or_newer(__version__, "0.1.0"))
        self.assertEqual((ROOT / "VERSION").read_text(encoding="utf-8").strip(), __version__)


if __name__ == "__main__":
    unittest.main()
