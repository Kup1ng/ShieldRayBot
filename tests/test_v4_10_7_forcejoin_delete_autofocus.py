"""v4.10.8 — force-join fail-closed, user delete wallet warn, no autofocus."""

from __future__ import annotations

import asyncio
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock


ROOT = Path(__file__).resolve().parents[1]
START = (ROOT / "app/bot/handlers/start.py").read_text(encoding="utf-8")
MW = (ROOT / "app/bot/middlewares.py").read_text(encoding="utf-8")


class ForceJoinFixTests(unittest.TestCase):
    def test_normalizes_tme_and_username(self):
        from app.services.users import (
            normalize_force_join_channel_id,
            parse_force_join_channels,
        )

        self.assertEqual(normalize_force_join_channel_id("https://t.me/MyChan"), "@mychan")
        self.assertEqual(normalize_force_join_channel_id("mychan"), "@mychan")
        self.assertEqual(normalize_force_join_channel_id("-100123"), "-100123")
        raw = '[{"id":"https://t.me/must","required":true},{"id":"@opt","required":false}]'
        self.assertEqual(parse_force_join_channels(raw), ["@must"])

    def test_blocks_on_unverified_and_missing(self):
        self.assertIn("force_join_block_message", MW)
        self.assertIn("if missing or unverified", MW)
        self.assertIn("هنوز عضو کانال‌ها نشده‌اید", MW)
        self.assertIn("clear_force_join_member_cache", START)
        self.assertIn("missing or unverified", START)
        # deep-link sub_ must not bypass the gate
        sub_idx = START.find('args.startswith("sub_")')
        force_idx = START.find("check_force_join_all")
        self.assertGreater(sub_idx, force_idx)

    def test_does_not_cache_negative_membership(self):
        from app.bot import middlewares as mw

        mw._FORCE_JOIN_MEMBER_CACHE.clear()
        bot = AsyncMock()
        member = MagicMock()
        member.status = "left"
        bot.get_chat_member = AsyncMock(return_value=member)

        async def _run():
            self.assertIs(await mw.check_force_join_member(bot, 7, "@chan"), False)
            self.assertEqual(mw._FORCE_JOIN_MEMBER_CACHE, {})
            member.status = "member"
            self.assertIs(await mw.check_force_join_member(bot, 7, "@chan"), True)
            self.assertTrue(mw._FORCE_JOIN_MEMBER_CACHE)

        asyncio.run(_run())

    def test_fail_closed_when_api_errors(self):
        from app.bot import middlewares as mw

        mw._FORCE_JOIN_MEMBER_CACHE.clear()
        bot = AsyncMock()
        bot.get_chat_member = AsyncMock(side_effect=RuntimeError("chat not found"))

        async def _run():
            missing, unverified = await mw.check_force_join_all(bot, 1, ["@chan"])
            self.assertEqual(missing, [])
            self.assertEqual(unverified, ["@chan"])
            text = mw.force_join_block_message(missing, unverified)
            self.assertIn("تأیید", text)
            self.assertIn("ادمین", text)

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
