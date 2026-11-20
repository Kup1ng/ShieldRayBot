"""Panel IA: domain settings modals + finance hub."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "app/web/templates"


class DomainSettingsRedirectTests(unittest.TestCase):
    def test_bot_settings_tabs_slimmed(self):
        from app.services.users import SETTINGS_DOMAIN_REDIRECTS, SETTINGS_TABS

        keys = {k for k, _ in SETTINGS_TABS}
        for removed in ("payment", "supports", "reseller"):
            self.assertNotIn(removed, keys)
            self.assertIn(removed, SETTINGS_DOMAIN_REDIRECTS)
        self.assertIn("loyalty", SETTINGS_DOMAIN_REDIRECTS)
        self.assertEqual(SETTINGS_DOMAIN_REDIRECTS["reseller"], "/resellers")

    def test_shop_settings_tabs_slimmed(self):
        from app.services.resellers import (
            RESELLER_SETTINGS_TABS,
            SHOP_SETTINGS_DOMAIN_POST_TABS,
            SHOP_SETTINGS_DOMAIN_REDIRECTS,
        )

        keys = {k for k, _ in RESELLER_SETTINGS_TABS}
        self.assertNotIn("payment", keys)
        self.assertNotIn("supports", keys)
        self.assertEqual(
            set(SHOP_SETTINGS_DOMAIN_REDIRECTS),
            set(SHOP_SETTINGS_DOMAIN_POST_TABS),
        )
        self.assertIn("loyalty", SHOP_SETTINGS_DOMAIN_REDIRECTS)

    def test_nav_has_finance_not_separate_orders_payments(self):
        from tests.sidebar_view import owner_sidebar

        shop = owner_sidebar()["shop"]
        self.assertIn(("مالی", "/finance"), shop)
        # Separate sidebar entries for orders/payments removed
        self.assertFalse({"/orders", "/payments"} & {href for _, href in shop})


class DomainModalTemplateTests(unittest.TestCase):

    def test_bot_settings_nav_is_last(self):
        from tests.sidebar_view import labels, owner_sidebar

        shop = labels(owner_sidebar()["shop"])
        self.assertEqual(shop[-1], "تنظیمات ربات")
        self.assertLess(shop.index("بازاریابی"), shop.index("تنظیمات ربات"))


    def test_legacy_order_payment_templates_removed(self):
        self.assertFalse((TEMPLATES / "orders.html").exists())
        self.assertFalse((TEMPLATES / "payments.html").exists())


class DomainSettingGroupsTests(unittest.TestCase):
    def test_support_and_referral_groups_split(self):
        from app.services.users import (
            ENTRY_APPROVAL_GROUP,
            SETTING_GROUPS,
            TAB_SETTING_GROUPS,
            keys_for_tab,
        )

        self.assertIn("متن پشتیبانی ربات", SETTING_GROUPS)
        self.assertIn("متن دعوت دوستان", SETTING_GROUPS)
        msg_keys = {f[0] for f in SETTING_GROUPS["متن پیام‌ها"]}
        self.assertNotIn("support_text", msg_keys)
        self.assertNotIn("referral_text", msg_keys)
        self.assertEqual(keys_for_tab("supports"), {"support_text"})
        # The referral wallet bonus sits with the referral text, not among payment methods
        self.assertEqual(keys_for_tab("loyalty"), {"referral_text", "referral_bonus"})
        self.assertNotIn("referral_bonus", keys_for_tab("payment"))
        # Required-referral moved from payment modal → limits tab
        self.assertEqual(
            keys_for_tab("payment") & {"referral_required", "referral_required_text"},
            set(),
        )
        self.assertEqual(
            keys_for_tab("limits") & {"referral_required", "referral_required_text"},
            {"referral_required", "referral_required_text"},
        )
        # Entry approval comes first, right under the requests list it controls.
        self.assertEqual(TAB_SETTING_GROUPS["limits"][:2], [ENTRY_APPROVAL_GROUP, "معرف اجباری"])
        self.assertEqual(TAB_SETTING_GROUPS["payment"][:2], ["کیف پول", "کارت به کارت"])
        self.assertIn("معرف اجباری", SETTING_GROUPS)
        self.assertEqual(
            {f[0] for f in SETTING_GROUPS["معرف اجباری"]},
            {"referral_required", "referral_required_text"},
        )
        self.assertEqual({f[0] for f in SETTING_GROUPS["متن دعوت دوستان"]}, {"referral_bonus", "referral_text"})


class SafeNextTests(unittest.TestCase):
    def test_safe_internal_next_blocks_open_redirects(self):
        from app.api.safe_next import safe_internal_next

        self.assertEqual(
            safe_internal_next("/finance?tab=orders&settings=payment", "/home"),
            "/finance?tab=orders&settings=payment",
        )
        self.assertEqual(safe_internal_next("//evil.example", "/home"), "/home")
        self.assertEqual(safe_internal_next("https://evil.example/", "/home"), "/home")
        self.assertEqual(safe_internal_next("/finance\nLocation: x", "/home"), "/home")
        self.assertEqual(safe_internal_next("/not-allowed", "/home"), "/home")
        self.assertEqual(safe_internal_next("  /tickets?supports=1  ", "/home"), "/tickets?supports=1")


class PanelSettingsNavPolishTests(unittest.TestCase):

    def test_password_field_placeholders_are_clean_rtl(self):
        css = (ROOT / "app/web/static/panel.css").read_text(encoding="utf-8")
        self.assertIn("padding-right: var(--space-2)", css)
        self.assertIn("padding-left: var(--space-5)", css)
        # Physical padding lives on the main .pw-field input rule (not auth-form).
        self.assertIn(
            ".pw-field input {\n  width: 100%;\n  margin-top: 0;",
            css,
        )
        field = css.split(".pw-field input {\n  width: 100%;", 1)[1].split("}", 1)[0]
        self.assertIn("padding-right: var(--space-2)", field)
        self.assertIn("padding-left: var(--space-5)", field)
        self.assertIn("text-align: right", field)
        ph = css.split(".pw-field input::placeholder {", 1)[1].split("}", 1)[0]
        self.assertIn("direction: rtl", ph)
        self.assertIn("text-align: right", ph)

    def test_brand_logo_and_topbar_metrics(self):
        css = (ROOT / "app/web/static/panel.css").read_text(encoding="utf-8")
        logo = css.split(".brand-logo {", 1)[1].split("}", 1)[0]
        self.assertIn("var(--brand-logo-size)", logo)
        self.assertIn("--brand-logo-size: 40px", css)
        # Content band keeps the old 58px top air; bottom is half of --page-title-gap
        self.assertIn("--topbar-content-h: 58px;", css)
        self.assertIn("--topbar-pad-bottom: var(--space-1_5);", css)
        self.assertIn(
            "--topbar-h: calc(var(--topbar-content-h) + var(--topbar-pad-bottom));",
            css,
        )
        self.assertNotIn("--topbar-pad-top:", css)
        self.assertNotIn("--topbar-h: 58px", css)

