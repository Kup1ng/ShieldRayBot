"""v4.1.2 — concise reseller delivery message; remove /rsetup one-time links."""

from __future__ import annotations

import unittest
from pathlib import Path

from app.services.resellers import format_credentials_message

ROOT = Path(__file__).resolve().parents[1]


class CredentialsMessageV412Tests(unittest.TestCase):
    def test_web_login_only_and_no_login_url(self):
        text = format_credentials_message(
            {
                "web_username": "shop_x",
                "web_password": "Aa1!bbbbbbbb",
                "panel_url": "https://panel.example",
                "pg_panel_url": "https://pg.example/x",
                "pg_admin_username": "shop_pg",
            }
        )
        self.assertIn("https://panel.example", text)
        self.assertIn("shop_x", text)
        self.assertIn("Aa1!bbbbbbbb", text)
        self.assertNotIn("/login", text)
        self.assertNotIn("rsetup", text)
        self.assertNotIn("pg.example", text)
        self.assertNotIn("shop_pg", text)
        self.assertIn("داشبورد وب‌پنل", text)
        self.assertNotIn("کمیسیون", text)

    def test_no_setup_url_even_if_passed(self):
        text = format_credentials_message(
            {
                "web_username": "u",
                "web_password": "p",
                "panel_url": "https://p.example",
                "setup_url": "https://p.example/rsetup/deadbeef",
            }
        )
        self.assertNotIn("rsetup", text)
        self.assertNotIn("یک‌بارمصرف", text)
        self.assertNotIn("کمیسیون", text)


class RsetupRemovedV412Tests(unittest.TestCase):
    def test_no_rsetup_surface(self):
        self.assertFalse((ROOT / "app/api/reseller_setup.py").exists())
        self.assertFalse((ROOT / "app/web/templates/reseller_setup.html").exists())
        edit = (ROOT / "app/web/templates/reseller_edit.html").read_text(encoding="utf-8")
        self.assertNotIn("reissue_setup", edit)
        src = (ROOT / "app/services/resellers.py").read_text(encoding="utf-8")
        self.assertNotIn("new_setup_token", src)
        self.assertNotIn("setup_url", src)
        provision = src.split("async def provision_reseller", 1)[1].split(
            "def format_credentials_message", 1
        )[0]
        self.assertNotIn("rsetup", provision)


if __name__ == "__main__":
    unittest.main()
