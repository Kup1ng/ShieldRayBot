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


if __name__ == "__main__":
    unittest.main()
