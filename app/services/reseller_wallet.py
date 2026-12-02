"""Manual increase or decrease of a reseller's wallet by the platform owner.

A reseller has one wallet (``BotUser.wallet_balance``), changed like any user's wherever the
change is made: reseller page, user page or bot. After the change is committed the reseller is
told in Telegram.
"""

from __future__ import annotations

import asyncio
import hashlib
import html
import logging
import secrets
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import BotUser, ResellerProfile
from app.services.bot_user_admin import (
    MAX_ADMIN_WALLET_CREDIT,
    MIN_ADMIN_WALLET_ADJUST,
    admin_adjust_user_wallet,
    parse_admin_wallet_mode,
)
from app.services.formatting import format_toman
from app.services.platform_identity import deliverable_telegram_id
from app.services.reseller_bots import open_notify_bot_for_reseller, open_notify_bot_for_user
from app.services.staff_notice_buttons import shop_panel_markup

logger = logging.getLogger(__name__)

# Follow-up tasks are kept referenced until they finish so they are not garbage collected.
_followups: set[asyncio.Task[None]] = set()
# WalletTransaction.idempotency_key is String(128) and the ledger adds a short scope prefix,
# so a longer client key (the reseller form puts the note in it) is digested to fit.
MAX_CLIENT_KEY_LENGTH = 64


@dataclass(frozen=True, slots=True)
class WalletChange:
    reseller_user_id: int
    mode: str  # credit | debit
    amount: int
    balance: int
    note: str | None
    # The same form or button sent again: nothing changed, nobody is told twice.
    replayed: bool = False


async def load_reseller_profile(session: AsyncSession, user_id: int) -> ResellerProfile | None:
    return (
        await session.execute(select(ResellerProfile).where(ResellerProfile.user_id == int(user_id)))
    ).scalar_one_or_none()


def _client_key(raw: str | None) -> str:
    key = (raw or "").strip() or secrets.token_hex(16)
    if len(key) <= MAX_CLIENT_KEY_LENGTH:
        return key
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _checked_amount(amount: object) -> int:
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        raise ValueError("مبلغ باید مثبت باشد")
    if amount < MIN_ADMIN_WALLET_ADJUST:
        raise ValueError(f"حداقل مبلغ {MIN_ADMIN_WALLET_ADJUST:,} تومان است")
    if amount > MAX_ADMIN_WALLET_CREDIT:
        raise ValueError(f"سقف تنظیم دستی {MAX_ADMIN_WALLET_CREDIT:,} تومان است")
    return amount


async def adjust_reseller_wallet(
    session: AsyncSession,
    user: BotUser,
    amount: int,
    *,
    mode: str,
    actor: str,
    note: str | None = None,
    idempotency_key: str | None = None,
) -> WalletChange:
    """Apply and commit one manual change; raise ValueError with a safe message when refused.

    ``idempotency_key`` is a client nonce; ``admin_adjust_user_wallet`` scopes it with the
    user and the direction. Without one (a form opened before the key existed) a fresh
    nonce is used; a long one is digested so it fits the ledger key.
    """
    direction = parse_admin_wallet_mode(mode)
    amt = _checked_amount(amount)
    clean_note = (note or "").strip()[:200] or None
    change = await admin_adjust_user_wallet(
        session,
        user,
        amt,
        mode=direction,
        actor=actor,
        note=clean_note,
        request_key=_client_key(idempotency_key),
    )
    return WalletChange(
        reseller_user_id=int(user.id),
        mode=direction,
        amount=amt,
        balance=int(change.balance_after),
        note=clean_note,
        replayed=change.replayed,
    )


def change_notice(change: WalletChange) -> str:
    """The reseller's Telegram notice; the admin note is escaped customer-facing text."""
    head = "➕ <b>کیف پول شما شارژ شد</b>" if change.mode == "credit" else "➖ <b>از کیف پول شما کسر شد</b>"
    lines = [
        head,
        f"مبلغ: <b>{format_toman(change.amount)}</b>",
        f"موجودی فعلی: <b>{format_toman(change.balance)}</b>",
    ]
    if change.note:
        lines.append(f"توضیح: {html.escape(change.note)}")
    return "\n".join(lines)


async def _send_reseller_notice(session: AsyncSession, reseller_user_id: int, text: str) -> None:
    """Telegram notice through the reseller's shop bot, else the main bot."""
    user = await session.get(BotUser, int(reseller_user_id))
    telegram_id = deliverable_telegram_id(getattr(user, "telegram_id", None))
    if user is None or telegram_id is None:
        return
    bot, should_close = await open_notify_bot_for_reseller(session, int(reseller_user_id))
    if bot is None:
        bot, should_close = await open_notify_bot_for_user(session, user, shop_id=None)
    try:
        await bot.send_message(int(telegram_id), text, parse_mode="HTML", reply_markup=shop_panel_markup())
    finally:
        if should_close:
            await bot.session.close()


async def send_reseller_notice(session: AsyncSession, reseller_user_id: int, text: str) -> None:
    """Telegram notice to a shop's owner (HTML ``text`` built by the caller with escaped values)."""
    await _send_reseller_notice(session, reseller_user_id, text)


async def _run_followups(change: WalletChange) -> None:
    # Own session: the request's session is closed by the time this runs.
    from app.db.session import SessionLocal

    async with SessionLocal() as session:
        try:
            await _send_reseller_notice(session, change.reseller_user_id, change_notice(change))
        except Exception:  # noqa: BLE001 - the notice is best effort; the change is already committed
            logger.warning("wallet change notice failed reseller=%s", change.reseller_user_id, exc_info=True)


def schedule_followups(change: WalletChange) -> None:
    """Notify the reseller after the change is committed."""
    if change.replayed:
        return
    task = asyncio.get_running_loop().create_task(_run_followups(change), name="reseller-wallet-followup")
    _followups.add(task)
    task.add_done_callback(_followups.discard)
