"""The web group message form carries a one-time token, so a repeated submit queues one broadcast."""

from __future__ import annotations

import re

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import BroadcastLog
from tests.test_update_owner_only import OWNER_SESSION, SHOP_SESSION, RoutesHarness

TOKEN = "0123456789abcdef0123456789abcdef"


class BroadcastRequestTokenTests(RoutesHarness):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    async def post(self, data: dict[str, str]):
        cookie = f"session={self.signer.dumps(OWNER_SESSION)}; csrf=token"
        headers = {"cookie": cookie, "x-csrf-token": "token", "origin": "http://panel.test"}
        return await self.client.post("/broadcast", headers=headers, data=data)

    async def broadcast_count(self) -> int:
        async with self.sessions() as session:
            return int(await session.scalar(select(func.count()).select_from(BroadcastLog)) or 0)

    async def test_the_page_data_carries_a_fresh_token(self) -> None:
        first = (await self.call(OWNER_SESSION, "GET", "/api/panel/broadcast")).json()["request_token"]
        second = (await self.call(OWNER_SESSION, "GET", "/api/panel/broadcast")).json()["request_token"]
        self.assertRegex(first, re.compile(r"^[0-9a-f]{32}$"))
        self.assertNotEqual(first, second)

    async def test_only_the_owner_reads_the_platform_page_data(self) -> None:
        refused = await self.call(SHOP_SESSION, "GET", "/api/panel/broadcast")
        self.assertIn(refused.status_code, (303, 403))
        self.assertNotIn("history", refused.text)
        self.assertEqual((await self.call(OWNER_SESSION, "GET", "/api/panel/broadcast")).status_code, 200)

    async def test_a_repeated_submit_with_the_same_token_queues_one_broadcast(self) -> None:
        for _ in range(2):
            response = await self.post({"audience": "all", "text": "سلام", "request_token": TOKEN})
            self.assertEqual(response.status_code, 303)
        self.assertEqual(await self.broadcast_count(), 1)

    async def test_without_a_token_each_submit_is_its_own_broadcast(self) -> None:
        for _ in range(2):
            await self.post({"audience": "all", "text": "سلام"})
        self.assertEqual(await self.broadcast_count(), 2)

    async def test_a_stray_angle_bracket_is_escaped_instead_of_failing_every_send(self) -> None:
        await self.post({"audience": "all", "text": "قیمت < ۱۰۰ و <b>تخفیف</b>", "request_token": TOKEN})
        async with self.sessions() as session:
            stored = await session.scalar(select(BroadcastLog.text))
        self.assertEqual(stored, "قیمت &lt; ۱۰۰ و <b>تخفیف</b>")

    async def test_an_unclosed_tag_is_refused_and_nothing_is_queued(self) -> None:
        response = await self.post({"audience": "all", "text": "<b>تخفیف", "request_token": TOKEN})
        self.assertEqual(response.status_code, 303)
        self.assertIn("err=", response.headers["location"])
        self.assertEqual(await self.broadcast_count(), 0)
