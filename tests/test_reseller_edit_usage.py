"""The reseller edit body shows PasarGuard usage and the wallet as a stat tile."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from app.api.app import templates
from app.services.pg_overview import _meter

GB = 1024**3


def _limits(*, users_used: int = 10, traffic_used: int = 5 * GB) -> dict:
    return {
        "ready": True, "username": "<b>shop</b>", "status_label": "فعال", "status_badge": "approved",
        "role_name": "basic", "lifetime_text": "1.79 ترابایت",
        "users": _meter(label="کاربران", used=users_used, limit=20, used_label="", remain_label="", format_value=str),
        "traffic": _meter(label="حجم", used=traffic_used, limit=10 * GB, used_label="", remain_label="",
                          format_value=str, kind="bytes"),
    }


def _render(*, pg_limits: dict | None = None, balance: int = 0) -> str:
    profile = SimpleNamespace(is_active=True, pg_admin_username="shop")
    return templates.env.get_template("_reseller_edit_body.html").render(
        request=SimpleNamespace(url=SimpleNamespace(path="/resellers"), state=SimpleNamespace(), query_params={}),
        user=SimpleNamespace(id=7, wallet_balance=balance, full_name="r", username="r", telegram_id=1, role="reseller"),
        profile=profile, topup_nonce="n" * 16, staff={"role": "admin"}, pg_limits=pg_limits,
    )


class ResellerEditUsageTests(unittest.TestCase):
    def test_the_wallet_is_one_stat_tile_with_its_adjust_form(self) -> None:
        html = _render(balance=12_000)
        self.assertEqual(html.count('class="reseller-stat-grid"'), 1)
        self.assertIn("۱۲٬۰۰۰", html.split('class="reseller-stat-grid"')[1].split("</section>")[0])
        self.assertIn('action="/resellers/7/billing-topup"', html)

    def test_usage_shows_escaped_admin_chip_and_lifetime_total(self) -> None:
        html = _render(pg_limits=_limits())
        self.assertIn("&lt;b&gt;shop&lt;/b&gt;", html)
        self.assertNotIn("<b>shop</b>", html)
        self.assertIn("مصرف کل از ابتدا", html)
        self.assertIn("1.79 ترابایت", html)

    def test_exhausted_quota_is_called_out(self) -> None:
        self.assertIn("سقف تعداد کاربران پر شده است", _render(pg_limits=_limits(users_used=20)))
        self.assertNotIn("سقف تعداد کاربران پر شده است", _render(pg_limits=_limits()))

    def test_delete_warning_keeps_the_balance_in_one_line_of_copy(self) -> None:
        html = _render(balance=450_000)
        box = html.split("user-edit-wallet-delete-warn-amt")[1].split("</strong>")[0]
        self.assertIn("۴۵۰٬۰۰۰", box)
        self.assertIn('<div class="flash-copy">', html.split("user-edit-wallet-delete-warn-amt")[0][-200:])
        self.assertNotIn("user-edit-wallet-delete-warn", _render(balance=0))


if __name__ == "__main__":
    unittest.main()
