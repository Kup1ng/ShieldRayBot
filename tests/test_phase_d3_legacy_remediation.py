"""Phase D3 — legacy remediation: status flags, confirm-align, inventory, no conversion."""

from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.services.pg_staff_access import (
    classify_staff_cohort,
    staff_remediation_flags,
)


_OK = "AaBb12!secret"


def _row(
    *,
    pg: str = "staff1",
    web: str | None = None,
    active: bool = True,
    enc: str | None = "encblob",
    rid: int = 1,
):
    return SimpleNamespace(
        id=rid,
        pg_username=pg,
        web_username=web if web is not None else pg,
        is_active=active,
        pg_admin_password_enc=enc,
        pg_role_id=None,
        note=None,
    )


class CohortHelperTests(unittest.TestCase):

    def test_null_enc_aligned_l1(self):
        row = _row(enc=None)
        with patch(
            "app.services.pg_staff_access.staff_has_stored_pg_password",
            return_value=False,
        ):
            self.assertEqual(classify_staff_cohort(row), "L1")
            flags = staff_remediation_flags(row)
            self.assertFalse(flags["credentials_ready"])
            self.assertTrue(flags["username_aligned"])
            self.assertTrue(flags["needs_remediation"])


    def test_enc_mismatch_l4(self):
        row = _row(web="legacyweb")
        with patch(
            "app.services.pg_staff_access.staff_has_stored_pg_password",
            return_value=True,
        ):
            self.assertEqual(classify_staff_cohort(row), "L4")
            flags = staff_remediation_flags(row)
            self.assertTrue(flags["credentials_ready"])
            self.assertFalse(flags["username_aligned"])
            self.assertTrue(flags["needs_remediation"])

    def test_inactive_l5(self):
        row = _row(active=False)
        with patch(
            "app.services.pg_staff_access.staff_has_stored_pg_password",
            return_value=True,
        ):
            self.assertEqual(classify_staff_cohort(row), "L5")


class InventoryHelperTests(unittest.IsolatedAsyncioTestCase):
    async def test_inventory_shapes_rows(self):
        from app.services import pg_staff_access as psa

        rows = [
            _row(pg="a", web="a", rid=1),
            _row(pg="b", web="other", rid=2, enc=None),
        ]
        with (
            patch.object(psa, "list_access_rows", new=AsyncMock(return_value=rows)),
            patch(
                "app.services.pg_staff_access.staff_has_stored_pg_password",
                side_effect=lambda r: bool(getattr(r, "pg_admin_password_enc", None)),
            ),
        ):
            out = await psa.inventory_staff_remediation(AsyncMock())
        self.assertEqual(len(out), 2)
        by_pg = {r["pg_username"]: r for r in out}
        self.assertEqual(by_pg["a"]["cohort"], "L3")
        self.assertFalse(by_pg["a"]["needs_remediation"])
        self.assertEqual(by_pg["b"]["cohort"], "L2")
        self.assertTrue(by_pg["b"]["needs_remediation"])
        # No secret fields
        for r in out:
            self.assertNotIn("pg_admin_password_enc", r)
            self.assertNotIn("web_password_hash", r)


class InventoryScriptTests(unittest.TestCase):
    def test_inventory_script_read_only(self):
        src = Path("scripts/list_pg_staff_remediation.py").read_text(encoding="utf-8")
        self.assertIn("inventory_staff_remediation", src)
        self.assertIn("Never prints passwords", src)
        self.assertNotIn("provision_existing", src)


if __name__ == "__main__":
    unittest.main()
