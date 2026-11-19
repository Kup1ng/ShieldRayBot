"""Phase D2 — linking an existing PasarGuard admin to a shop leaves old staff-access rows alone."""

from __future__ import annotations

import unittest
from pathlib import Path



_OK = "AaBb12!secret"


class ProvisionLeavesStaffRowsAloneTests(unittest.TestCase):
    def test_linking_never_revokes_or_purges_a_staff_row(self):
        """Linking must not delete an old staff-access row: that would purge its principal tree too."""
        src = Path("app/services/resellers.py").read_text(encoding="utf-8")
        start = src.find("async def provision_existing_pg_admin")
        fn = src[start : src.find("\nasync def ", start + 1)]
        self.assertNotIn("revoke_web_access", fn)
        self.assertNotIn("purge_principal_for_pg_staff", fn)


if __name__ == "__main__":
    unittest.main()
