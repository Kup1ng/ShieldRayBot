"""The customer's wallet history is shown as a Telegram rich message, with the text screen as fallback."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.types import InlineKeyboardMarkup, InputRichMessage

from app.bot import nav_inline
from app.bot.handlers import wallet as wallet_h
from app.services.formatting import format_toman
from app.services.numbers import to_fa_digits as fa
from app.services.wallet import ActivityLine
from app.services.wallet_activity_view import activity_rich, activity_text

CURRENCY = "تومان"
MARKUP = InlineKeyboardMarkup(inline_keyboard=[])


def dumped(rich: InputRichMessage) -> dict[str, Any]:
    return rich.model_dump(mode="json", exclude_none=True)


def texts(node: Any) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, list):
        return [s for item in node for s in texts(item)]
    if isinstance(node, dict):
        return [s for key, value in node.items() if key not in {"type", "align", "valign"} for s in texts(value)]
    return []


def tables(rich: InputRichMessage) -> list[list[list[list[str]]]]:
    return [
        [[texts(cell.get("text")) for cell in row] for row in block["cells"]]
        for block in dumped(rich)["blocks"]
        if block["type"] == "table"
    ]


def line(amount: int, reason: str, created_at: datetime | None) -> ActivityLine:
    return ActivityLine(amount=amount, reason=reason, created_at=created_at, sort_id=1)


class WalletActivityTests(unittest.TestCase):
    def test_text_escapes_reasons_and_signs_credits(self) -> None:
        text = activity_text([line(5000, "<b>x</b>", None)], currency=CURRENCY)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", text)
        self.assertIn("+" + format_toman(5000, CURRENCY), text)

    def test_rich_table_has_tehran_dates_signed_amounts_and_plain_reasons(self) -> None:
        rows = [
            line(-2000, "<b>خرید</b>", datetime(2026, 11, 28, 20, 0, tzinfo=timezone.utc)),
            line(5000, "شارژ", datetime(2026, 11, 28, 20, 0)),  # stored naive: read as UTC
            line(1000, "هدیه", None),
        ]
        (grid,) = tables(activity_rich(rows, currency=CURRENCY))
        self.assertEqual(grid[0], [["تاریخ"], ["مبلغ"], ["شرح"]])
        self.assertEqual(grid[1], [["۲۰۲۶/۱۱/۲۸ ۲۳:۳۰"], [fa(format_toman(-2000, CURRENCY))], ["<b>خرید</b>"]])
        self.assertEqual(grid[2][0], ["۲۰۲۶/۱۱/۲۸ ۲۳:۳۰"])
        self.assertEqual(grid[3][0], ["—"])

    def test_reasons_keep_their_own_digits(self) -> None:
        (grid,) = tables(activity_rich([line(5000, "سفارش 1205", None)], currency=CURRENCY))
        self.assertEqual(grid[1][2], ["سفارش 1205"])

    def test_no_activity_means_no_rich_layout(self) -> None:
        self.assertIsNone(activity_rich([], currency=CURRENCY))
        self.assertIn("تراکنشی ثبت نشده.", activity_text([], currency=CURRENCY))


class WalletHandlerTests(unittest.IsolatedAsyncioTestCase):
    async def test_wallet_history_button_sends_rich_with_the_text_fallback(self) -> None:
        callback = MagicMock(answer=AsyncMock(), message=MagicMock())
        rows = [line(5000, "شارژ", None)]
        with (
            patch.object(wallet_h, "get_all_settings", AsyncMock(return_value={})),
            patch.object(wallet_h, "list_activity", AsyncMock(return_value=rows)),
            patch.object(wallet_h, "safe_edit_text", new_callable=AsyncMock) as edit,
        ):
            await wallet_h.wallet_tx(callback, MagicMock(), MagicMock(id=1))
        self.assertIn("شارژ", edit.await_args.args[1])
        self.assertIn("شارژ", texts(dumped(edit.await_args.kwargs["rich_message"])))


class PresentRichPanelTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.rich = activity_rich([line(5000, "شارژ", None)], currency=CURRENCY)

    def message(self, *, from_bot: bool) -> MagicMock:
        msg = MagicMock(from_user=SimpleNamespace(is_bot=from_bot))
        msg.edit_text = AsyncMock()
        msg.answer = AsyncMock(return_value=MagicMock())
        msg.answer_rich = AsyncMock(return_value=MagicMock())
        return msg

    async def present(self, msg: MagicMock) -> Any:
        with patch.object(nav_inline, "sweep_above", AsyncMock()), patch.object(nav_inline, "note_throwaway"):
            return await nav_inline.present_inline_only(msg, text="text panel", inline=MARKUP, rich_message=self.rich)

    async def test_a_bot_panel_is_edited_into_the_rich_layout(self) -> None:
        msg = self.message(from_bot=True)
        self.assertIs(await self.present(msg), msg)
        self.assertIs(msg.edit_text.await_args.kwargs["rich_message"], self.rich)
        msg.answer.assert_not_awaited()

    async def test_a_refused_rich_edit_edits_the_same_panel_as_text(self) -> None:
        msg = self.message(from_bot=True)
        msg.edit_text.side_effect = [TelegramBadRequest(method=MagicMock(), message="Bad Request: no rich"), None]
        self.assertIs(await self.present(msg), msg)
        self.assertEqual(msg.edit_text.await_args.args, ("text panel",))

    async def test_a_new_panel_is_sent_rich(self) -> None:
        msg = self.message(from_bot=False)
        await self.present(msg)
        self.assertIs(msg.answer_rich.await_args.kwargs["rich_message"], self.rich)
        msg.answer.assert_not_awaited()

    async def test_a_refused_rich_send_sends_the_text(self) -> None:
        msg = self.message(from_bot=False)
        msg.answer_rich.side_effect = TelegramBadRequest(method=MagicMock(), message="Bad Request: no rich")
        await self.present(msg)
        self.assertEqual(msg.answer.await_args.args, ("text panel",))

    async def test_a_send_that_may_have_arrived_is_not_repeated_as_text(self) -> None:
        msg = self.message(from_bot=False)
        msg.answer_rich.side_effect = TelegramNetworkError(method=MagicMock(), message="timeout")
        self.assertIsNone(await self.present(msg))
        msg.answer.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
