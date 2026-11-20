"""The reseller edit body shows the wallet as a stat tile and warns before a delete."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from app.api.app import templates


def _render(*, balance: int = 0) -> str:
    profile = SimpleNamespace(is_active=True)
    return templates.env.get_template("_reseller_edit_body.html").render(
        request=SimpleNamespace(url=SimpleNamespace(path="/resellers"), state=SimpleNamespace(), query_params={}),
        user=SimpleNamespace(id=7, wallet_balance=balance, full_name="r", username="r", telegram_id=1, role="reseller"),
        profile=profile, topup_nonce="n" * 16, staff={"role": "admin"},
    )


class ResellerEditUsageTests(unittest.TestCase):
    def test_the_wallet_is_one_stat_tile_with_its_adjust_form(self) -> None:
        html = _render(balance=12_000)
        self.assertEqual(html.count('class="reseller-stat-grid"'), 1)
        self.assertIn("۱۲٬۰۰۰", html.split('class="reseller-stat-grid"')[1].split("</section>")[0])
        self.assertIn('action="/resellers/7/billing-topup"', html)

    def test_no_panel_usage_block_is_rendered(self) -> None:
        html = _render(balance=1)
        self.assertNotIn("مصرف کل از ابتدا", html)

    def test_delete_warning_keeps_the_balance_in_one_line_of_copy(self) -> None:
        html = _render(balance=450_000)
        box = html.split("user-edit-wallet-delete-warn-amt")[1].split("</strong>")[0]
        self.assertIn("۴۵۰٬۰۰۰", box)
        self.assertIn('<div class="flash-copy">', html.split("user-edit-wallet-delete-warn-amt")[0][-200:])
        self.assertNotIn("user-edit-wallet-delete-warn", _render(balance=0))


if __name__ == "__main__":
    unittest.main()
