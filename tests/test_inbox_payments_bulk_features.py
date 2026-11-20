"""Tests for inbox dismissals, payment destinations, dashboard order."""

from __future__ import annotations

from pathlib import Path

import unittest


class InboxDismissalsTests(unittest.TestCase):
    def test_dismiss_service_file(self):
        src = Path("app/services/inbox_dismissals.py").read_text(encoding="utf-8")
        self.assertIn("MODE_24H", src)
        self.assertIn("MODE_FOREVER", src)
        self.assertIn("filter_inbox_context", src)
        self.assertIn("filter_action_center_for_staff", src)
        self.assertIn("clear_staff_dismissals", src)
        self.assertIn("staff_dismiss_key_candidates", src)
        self.assertIn("_action_center_active_keys", src)
        self.assertIn("SNOOZE_HOURS = 24", src)

    def test_dismiss_model(self):
        src = Path("app/db/models.py").read_text(encoding="utf-8")
        self.assertIn("class PanelInboxDismissal", src)


class PaymentDestinationsTests(unittest.TestCase):
    def test_legacy_migration_logic(self):
        src = Path("app/services/payment_destinations.py").read_text(encoding="utf-8")
        self.assertIn("def migrate_legacy_payment_settings", src)
        self.assertIn("def enrich_payment_settings", src)
        self.assertIn("KEY_CARDS", src)


class DashboardAndBulkTests(unittest.TestCase):

    def test_pay_dest_delete_button(self):
        js = Path("app/web/static/panel.js").read_text(encoding="utf-8")
        css = Path("app/web/static/panel.css").read_text(encoding="utf-8")
        self.assertIn("pay-dest-remove-btn", js)
        # Delete is a labelled trash icon, not a text button
        self.assertIn('class="ds-del pay-dest-remove pay-dest-remove-btn" aria-label="حذف"', js)
        self.assertNotIn(">حذف</button>", js)
        self.assertNotIn("pay-dest-actions", js)
        self.assertIn(".pay-dest-remove-btn", css)


if __name__ == "__main__":
    unittest.main()
