"""RTL/Persian UI guards + plans→PG template ACL bypass fix."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PlansTemplateCreateAclTests(unittest.TestCase):
    def test_helper_requires_exact_create_action(self):
        from app.services.plans_catalog import staff_can_create_pg_template

        reseller = {
            "role": "reseller",
            "pg_writes": {"templates": True},
            "pg_actions": {"templates": {"create": False, "update": True, "delete": False}},
        }
        self.assertFalse(staff_can_create_pg_template(reseller))
        reseller["pg_actions"]["templates"]["create"] = True
        self.assertTrue(staff_can_create_pg_template(reseller))

    def test_plans_create_uses_staff_pg_not_owner_token(self):
        src = (ROOT / "app/api/app.py").read_text(encoding="utf-8")
        block = src.split("if also_create_template:", 1)[1].split("from app.services.orders import parse_naming_form", 1)[0]
        self.assertIn("_staff_pg", block)
        self.assertIn("create_user_template", block)
        self.assertNotIn("get_pg().create_user_template", block)
        self.assertIn("staff_can_create_pg_template", block)


class PgMutationServerAclTests(unittest.TestCase):
    """Sensitive /pg write routes must gate on staff_pg_action / user actions."""

    def test_no_owner_token_in_staff_template_create_on_plans(self):
        src = (ROOT / "app/api/app.py").read_text(encoding="utf-8")
        # Global get_pg().create_user_template must not appear after also_create_template fix
        self.assertNotIn("await get_pg().create_user_template(", src)


if __name__ == "__main__":
    unittest.main()
