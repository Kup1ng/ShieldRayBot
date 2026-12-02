"""Applicant names and notes are user-controlled; Telegram HTML messages must escape them."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.bot.handlers import reseller_apply
from app.db.models import BotUser, Role

HOSTILE_NOTE = "Gold <a href='https://evil.example'>x</a> & <b>"
ESCAPED_NOTE = "Gold &lt;a href=&#x27;https://evil.example&#x27;&gt;x&lt;/a&gt; &amp; &lt;b&gt;"
HOSTILE_APPLICANT = "Eve <i>admin</i> & <a href='tg://user?id=1'>tap</a>"
ESCAPED_APPLICANT = "Eve &lt;i&gt;admin&lt;/i&gt; &amp; &lt;a href=&#x27;tg://user?id=1&#x27;&gt;tap&lt;/a&gt;"


def _assert_escaped(case: unittest.TestCase, text: str, escaped: str) -> None:
    case.assertIn(escaped, text)
    case.assertNotIn("<a href", text)
    case.assertNotIn("<i>", text)


class ResellerApplyMessageTests(unittest.IsolatedAsyncioTestCase):
    async def _submit(self, *, note: str | None) -> tuple[str, MagicMock]:
        bot = MagicMock(send_message=AsyncMock())
        user = BotUser(id=7, telegram_id=555, full_name=HOSTILE_APPLICANT, role=Role.USER.value)
        create = AsyncMock(return_value=SimpleNamespace(id=9, note=note))
        with (
            patch.object(reseller_apply, "create_application", create),
            patch.object(reseller_apply, "get_settings", lambda: SimpleNamespace(admin_ids=[111])),
        ):
            shown = await reseller_apply._submit(bot, AsyncMock(), user, note)
        return shown, bot.send_message

    async def test_owner_notice_escapes_the_applicant_and_the_note(self) -> None:
        _shown, send = await self._submit(note=HOSTILE_NOTE)
        notice = send.await_args.args[1]
        _assert_escaped(self, notice, ESCAPED_APPLICANT)
        _assert_escaped(self, notice, ESCAPED_NOTE)

    async def test_owner_notice_without_a_note_still_escapes_the_applicant(self) -> None:
        shown, send = await self._submit(note=None)
        _assert_escaped(self, send.await_args.args[1], ESCAPED_APPLICANT)
        self.assertNotIn("<a href", shown)


if __name__ == "__main__":
    unittest.main()
