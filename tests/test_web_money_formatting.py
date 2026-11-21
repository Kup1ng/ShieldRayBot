"""Money keeps its comma grouping in the bot's display."""

from __future__ import annotations

from app.services.formatting import format_toman


def test_existing_bot_money_format_is_preserved() -> None:
    assert format_toman(150000) == "\u200f150٬000 تومان"
