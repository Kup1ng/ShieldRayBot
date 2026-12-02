"""The phone header shows how many action-center items are waiting, read once and cached briefly."""

from __future__ import annotations

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.api.panel_session import session_payload
from app.services import panel_inbox
from app.services.panel_sidebar_cache import (
    invalidate_sidebar_counts,
    peek_sidebar_counts,
    sidebar_cache_key,
    store_sidebar_counts,
)
from tests.test_update_owner_only import OWNER_SESSION, RoutesHarness

STAFF = {"role": "reseller", "bot_user_id": 7}


class SidebarCacheCountTests(unittest.TestCase):
    def tearDown(self) -> None:
        invalidate_sidebar_counts()

    def test_cache_keeps_the_inbox_count_not_just_a_flag(self) -> None:
        store_sidebar_counts("reseller:7", 2, 5, True)
        self.assertEqual(peek_sidebar_counts("reseller:7"), (2, 5, True))

    def test_a_negative_count_is_stored_as_zero(self) -> None:
        store_sidebar_counts("reseller:7", 0, -3)
        self.assertEqual(peek_sidebar_counts("reseller:7"), (0, 0, False))


class SidebarInboxCountTests(unittest.TestCase):
    def setUp(self) -> None:
        panel_inbox.invalidate_inbox_sidebar_cache()

    def tearDown(self) -> None:
        panel_inbox.invalidate_inbox_sidebar_cache()

    def count(self, built: AsyncMock) -> int:
        with patch.object(panel_inbox, "build_inbox_context", built):
            return asyncio.run(panel_inbox.sidebar_inbox_count(None, None, STAFF))

    def test_returns_the_visible_item_count_and_reuses_it(self) -> None:
        built = AsyncMock(return_value={"inbox_count": 4})
        self.assertEqual(self.count(built), 4)
        self.assertEqual(self.count(built), 4)
        built.assert_awaited_once()

    def test_a_failed_build_shows_no_count(self) -> None:
        self.assertEqual(self.count(AsyncMock(side_effect=RuntimeError("db down"))), 0)


class SessionInboxCountTests(unittest.TestCase):
    def payload(self, count: object) -> dict:
        request = SimpleNamespace(state=SimpleNamespace(panel_inbox_count=count), cookies={})
        return session_payload(request, {"role": "admin", "permissions": [], "web_owner": True})["alerts"]

    def test_the_panel_session_carries_the_inbox_count_for_the_badges(self) -> None:
        alerts = self.payload(3)
        self.assertEqual(alerts["inbox_count"], 3)
        self.assertTrue(alerts["inbox"])

    def test_no_items_means_no_badge(self) -> None:
        for count in (0, None, -2):
            alerts = self.payload(count)
            self.assertEqual(alerts["inbox_count"], 0)
            self.assertFalse(alerts["inbox"])


class InboxListRefreshesTheBadgeTests(RoutesHarness):
    async def test_opening_the_inbox_drops_the_cached_badge_count(self) -> None:
        key = sidebar_cache_key(OWNER_SESSION)
        store_sidebar_counts(key, 0, 9)
        cookie = f"session={self.signer.dumps(OWNER_SESSION)}"
        response = await self.client.get("/api/panel/inbox", headers={"cookie": cookie})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(peek_sidebar_counts(key))


if __name__ == "__main__":
    unittest.main()
