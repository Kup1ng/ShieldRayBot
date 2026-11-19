"""Pre-merge authorization regression: PasarGuard role matrix + RTL payload safety."""
from __future__ import annotations

import pathlib
import re
import unittest

from app.services.pg_access import staff_pg_action, staff_user_actions
from app.services.plans_catalog import staff_can_create_pg_template


ROOT = pathlib.Path(__file__).resolve().parents[1]
APP_PY = (ROOT / "app" / "api" / "app.py").read_text(encoding="utf-8")
PANEL_JS = (ROOT / "app" / "web" / "static" / "panel.js").read_text(encoding="utf-8")
PANEL_CSS = (ROOT / "app" / "web" / "static" / "panel.css").read_text(encoding="utf-8")


class PgWriteRouteStaticAudit(unittest.TestCase):

    def test_plans_also_create_template_uses_staff_credentials(self):
        self.assertIn("staff_can_create_pg_template", APP_PY)
        idx = APP_PY.find("if also_create_template:")
        self.assertGreater(idx, 0)
        chunk = APP_PY[idx : idx + 2500]
        self.assertIn("_staff_pg(", chunk)
        self.assertIn("create_user_template", chunk)
        self.assertNotIn("get_pg().create_user_template", chunk)
        self.assertNotIn("await get_pg().create_user_template(", chunk)


class RoleMatrixAuthz(unittest.TestCase):

    def test_admin_bypasses_staff_pg_action(self):
        from app.services.pg_access import (
            full_pg_owner_features,
            map_pg_role_actions,
            role_user_actions,
        )

        admin = {
            "role": "admin",
            "pg_permissions": full_pg_owner_features(),
            "pg_actions": map_pg_role_actions({"is_owner": True}),
            "pg_user_actions": role_user_actions({"is_owner": True}),
            "pg_writes": {"templates": True},
            "pg_is_owner": True,
        }
        self.assertTrue(staff_pg_action(admin, "hosts", "create"))
        self.assertTrue(staff_pg_action(admin, "users", "delete"))
        self.assertTrue(staff_can_create_pg_template(admin))
        self.assertTrue(staff_user_actions(admin)["create"])
        # Hybrid fail-closed without enrichment
        self.assertFalse(staff_pg_action({"role": "admin"}, "hosts", "create"))

    def test_reseller_limited_permissions_denied(self):
        reseller = {
            "role": "reseller",
            "bot_user_id": 9,
            "pg_writes": {"hosts": False, "templates": True, "users": True},
            "pg_actions": {
                "hosts": {"create": False, "update": False, "delete": False},
                "templates": {"create": False, "update": True, "delete": False},
                "users": {"create": True, "update": False, "delete": False},
            },
            "pg_user_actions": {
                "create": True,
                "update": False,
                "delete": False,
                "reset_usage": False,
                "revoke_sub": False,
                "disable": False,
                "enable": False,
            },
        }
        self.assertFalse(staff_pg_action(reseller, "hosts", "create"))
        self.assertFalse(staff_can_create_pg_template(reseller))
        self.assertTrue(staff_pg_action(reseller, "templates", "update"))
        ua = staff_user_actions(reseller)
        self.assertTrue(ua["create"])
        self.assertFalse(ua["update"])
        self.assertFalse(ua["delete"])

    def test_pg_staff_limited_permissions_denied(self):
        staff = {
            "role": "pg_staff",
            "pg_admin_username": "s1",
            "pg_writes": {"groups": True},
            "pg_actions": {
                "groups": {"create": False, "update": True, "delete": False},
                "hosts": {"create": False, "update": False, "delete": False},
            },
            "pg_user_actions": {"create": False, "update": False, "delete": False},
        }
        self.assertFalse(staff_pg_action(staff, "groups", "create"))
        self.assertTrue(staff_pg_action(staff, "groups", "update"))
        self.assertFalse(staff_pg_action(staff, "hosts", "delete"))
        self.assertFalse(staff_user_actions(staff)["create"])


class RtlPayloadSafety(unittest.TestCase):
    def test_panel_js_digit_normalize_targets_number_inputs_only(self):
        self.assertIn('input[type="number"]', PANEL_JS)
        self.assertIn("normalizeNumberText", PANEL_JS)
        m = re.search(r"function unlockNumberInputs\([\s\S]*?\n      \}", PANEL_JS)
        self.assertIsNotNone(m)
        block = m.group(0)
        self.assertIn('input[type="number"]', block)
        self.assertNotIn('input[type="hidden"]', block)
        self.assertIn("function isNumericField", PANEL_JS)
        self.assertIn("function applyNormalize", PANEL_JS)


    def test_number_parser_accepts_persian_digits_same_int(self):
        from app.services.numbers import normalize_digits, parse_int

        self.assertEqual(normalize_digits("۱۲۳"), "123")
        self.assertEqual(parse_int("۱۲۳"), 123)
        self.assertEqual(parse_int("123"), 123)

    def test_user_create_payload_builder_unchanged_by_rtl(self):
        from app.services.pasarguard import build_user_create_payload

        payload = build_user_create_payload(
            username="alice_1",
            group_ids=[1, 2],
            data_limit=1024,
            expire_ts=1700000000,
            hwid_limit=3,
            note="web panel",
        )
        self.assertEqual(payload["username"], "alice_1")
        self.assertEqual(payload["group_ids"], [1, 2])
        self.assertEqual(payload["data_limit"], 1024)
        self.assertIn("expire", payload)
        self.assertEqual(payload["hwid_limit"], 3)
        self.assertEqual(payload["note"], "web panel")


if __name__ == "__main__":
    unittest.main()
