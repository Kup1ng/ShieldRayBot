"""Tests for unified PG+web credentials and reply-keyboard main menu (3.5.5)."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from app.bot.keyboards import (
    REPLY_ACTION_HOME,
    REPLY_ACTION_SHOP,
    _menu_layout,
    admin_reply_keyboard,
    main_reply_keyboard,
    reply_action_map,
)
from app.services.resellers import format_credentials_message


class ReplyKeyboardMenuTests(unittest.TestCase):
    def test_default_layout_is_compact(self):
        self.assertEqual(_menu_layout({}), "compact")
        self.assertEqual(_menu_layout({"menu_layout": "classic"}), "classic")

    def test_user_reply_keyboard_two_columns_when_compact(self):
        ui = {
            "menu_layout": "compact",
            "menu_order": "shop,wallet,support,loyalty",
            "btn_shop": "خرید",
            "btn_wallet": "کیف پول",
            "btn_support": "پشتیبانی",
            "btn_loyalty": "باشگاه",
            "btn_menu_home": "🏠 منوی اصلی",
        }
        kb = main_reply_keyboard("user", has_services=False, ui=ui)
        rows = kb.keyboard
        # 4 items → 2 compact rows + restart footer (home label is submenu-only)
        self.assertEqual(len(rows[0]), 2)
        self.assertEqual(len(rows[1]), 2)
        self.assertEqual(len(rows[-1]), 1)
        self.assertEqual(rows[-1][0].text, "🔄 شروع مجدد")
        self.assertFalse(kb.is_persistent)

    def test_guide_faq_stripped_from_reply_keyboard(self):
        ui = {
            "menu_layout": "compact",
            "menu_order": "shop,guide,faq,wallet",
            "btn_shop": "خرید",
            "btn_wallet": "کیف",
            "btn_guide": "راهنما",
            "btn_faq": "سوالات",
            "btn_menu_home": "🏠 منوی اصلی",
        }
        kb = main_reply_keyboard("user", has_services=False, ui=ui)
        flat = [b.text for row in kb.keyboard for b in row]
        self.assertIn("خرید", flat)
        self.assertIn("کیف", flat)
        self.assertNotIn("راهنما", flat)
        self.assertNotIn("سوالات", flat)

    def test_cancel_reply_is_cancel_only(self):
        from app.bot.keyboards import cancel_reply

        kb = cancel_reply({})
        flat = [b.text for row in kb.keyboard for b in row]
        self.assertEqual(flat, ["انصراف"])
        self.assertFalse(kb.is_persistent)

    def test_reply_action_map_resolves_labels(self):
        ui = {
            "menu_order": "shop,wallet",
            "btn_shop": "🟢 خرید",
            "btn_wallet": "کیف",
            "btn_menu_home": "🏠 منوی اصلی",
        }
        mapping = reply_action_map("user", has_services=False, ui=ui)
        self.assertEqual(mapping["🟢 خرید"], REPLY_ACTION_SHOP)
        self.assertEqual(mapping["🏠 منوی اصلی"], REPLY_ACTION_HOME)

    def test_admin_reply_keyboard_includes_hub_groups(self):
        from app.bot.keyboards import REPLY_ACTION_ADM_HUB_OPS, REPLY_ACTION_ADMIN_ORDERS

        ui = {
            "menu_layout": "compact",
            "btn_admin": "🛠 پنل ادمین",
            "btn_adm_orders": "🛒 سفارش‌ها",
            "btn_menu_home": "🏠 منوی اصلی",
            "btn_back": "⬅️ بازگشت",
        }
        mapping = reply_action_map("admin", ui=ui)
        self.assertEqual(mapping["🛒 سفارش‌ها"], REPLY_ACTION_ADMIN_ORDERS)
        self.assertEqual(mapping["🗓 عملیات روزانه"], REPLY_ACTION_ADM_HUB_OPS)
        main_flat = [
            b.text for row in main_reply_keyboard("admin", ui=ui).keyboard for b in row
        ]
        self.assertIn("🛠 پنل ادمین", main_flat)
        self.assertNotIn("🗓 عملیات روزانه", main_flat)
        flat = [b.text for row in admin_reply_keyboard(ui).keyboard for b in row]
        self.assertIn("🗓 عملیات روزانه", flat)
        self.assertIn("👤 افراد", flat)
        self.assertNotIn("🛒 سفارش‌ها", flat)
        self.assertNotIn("📊 داشبورد", flat)


class CredentialsMessageTests(unittest.TestCase):
    def test_web_login_block(self):
        text = format_credentials_message(
            {
                "web_username": "shop_abc",
                "web_password": "Secret1!",
                "panel_url": "https://panel.example",
            }
        )
        self.assertIn("وب‌پنل ربات", text)
        self.assertIn("shop_abc", text)
        self.assertIn("Secret1!", text)
        self.assertIn("https://panel.example", text)
        self.assertNotIn("/login", text)
        self.assertNotIn("rsetup", text)
        self.assertNotIn("پنل پاسارگارد", text)

    def test_missing_panel_url_asks_the_admin(self):
        text = format_credentials_message({"web_username": "web_x", "web_password": "WebPass1!"})
        self.assertIn("web_x", text)
        self.assertIn("آدرس هنوز تنظیم نشده", text)


class ApplyResellerPasswordTests(unittest.TestCase):
    def test_apply_password_updates_the_web_hash(self):
        from app.services.resellers import apply_reseller_panel_password

        profile = MagicMock()
        profile.web_username = "shop_abc"
        profile.web_password_hash = None

        with patch("app.services.web_auth.hash_password", return_value="hashed"):
            apply_reseller_panel_password(profile, "Strong-Pass-2468")

        self.assertEqual(profile.web_password_hash, "hashed")

    def test_weak_password_is_refused_and_the_hash_stays(self):
        from app.services.resellers import apply_reseller_panel_password

        profile = MagicMock()
        profile.web_username = "shop_abc"
        profile.web_password_hash = "old"

        with self.assertRaises(ValueError):
            apply_reseller_panel_password(profile, "1")
        self.assertEqual(profile.web_password_hash, "old")


if __name__ == "__main__":
    unittest.main()
