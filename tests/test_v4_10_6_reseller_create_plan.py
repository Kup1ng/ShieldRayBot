"""Creating a shop owner needs no package: the owner's form offers permission switches only."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from app.services.reseller_panel_list import MODE_OWNER, create_options_payload
from app.services.resellers import FEATURE_PERMS

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "app/web/static/panel.css").read_text(encoding="utf-8")


class ResellerCreateOptionsTests(unittest.IsolatedAsyncioTestCase):
    async def test_owner_create_form_offers_permissions_and_no_plan_choice(self):
        owner = {
            "role": "admin", "org_principal_id": 1, "org_depth": 0, "org_parent_id": None,
            "org_status": "active", "pg_is_owner": True,
        }
        options = await create_options_payload(AsyncMock(), owner)
        self.assertEqual(set(options), {"mode", "feature_perms", "color_tags"})
        self.assertEqual(options["mode"], MODE_OWNER)
        self.assertEqual([p["key"] for p in options["feature_perms"]], [key for key, _ in FEATURE_PERMS])


class PgAdminCreateResellerGateTests(unittest.TestCase):
    def test_css_hides_gated_reseller_fields(self):
        self.assertIn("#create-reseller-fields[hidden]", CSS)
        self.assertIn("create-reseller-fields[hidden]", CSS)
        self.assertIn("display: none !important", CSS)


class VersionTests(unittest.TestCase):
    def test_version(self):
        from app.version import __version__
        from app.services.updates import is_same_or_newer

        self.assertTrue(is_same_or_newer(__version__, "0.1.0"))
        self.assertEqual((ROOT / "VERSION").read_text(encoding="utf-8").strip(), __version__)


if __name__ == "__main__":
    unittest.main()
