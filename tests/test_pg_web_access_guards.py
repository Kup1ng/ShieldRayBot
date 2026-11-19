"""Guards: one web-panel login path per PasarGuard admin."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch


class ConflictGrantTests(unittest.IsolatedAsyncioTestCase):

    async def test_leftover_staff_access_does_not_block_reseller_link(self):
        from app.services.pg_staff_access import conflict_message_for_reseller_link

        staff = SimpleNamespace(id=3, web_username="s1")
        with (
            patch(
                "app.services.pg_staff_access.reseller_by_pg_username",
                new=AsyncMock(return_value=None),
            ),
            patch(
                "app.services.pg_staff_access.access_by_pg_username",
                new=AsyncMock(return_value=staff),
            ),
        ):
            msg = await conflict_message_for_reseller_link(AsyncMock(), "pg_y")
        self.assertIsNone(msg)

    async def test_reseller_link_allows_same_profile(self):
        from app.services.pg_staff_access import conflict_message_for_reseller_link

        same = SimpleNamespace(id=9, web_username="me", user_id=1)
        with (
            patch(
                "app.services.pg_staff_access.reseller_by_pg_username",
                new=AsyncMock(return_value=same),
            ),
            patch(
                "app.services.pg_staff_access.access_by_pg_username",
                new=AsyncMock(return_value=None),
            ),
        ):
            msg = await conflict_message_for_reseller_link(
                AsyncMock(), "pg_z", exclude_profile_id=9
            )
        self.assertIsNone(msg)


if __name__ == "__main__":
    unittest.main()
