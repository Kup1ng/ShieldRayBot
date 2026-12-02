"""Scheduler job: push panel alerts (new version, failed deliveries, missing panel users) to Telegram."""

from __future__ import annotations

import asyncio
import logging
from urllib.parse import urlsplit

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.session import SessionLocal
from app.services.notifications import _dispatch_dual_notify
from app.services.replaceable_notices import alert_replace_key, clear_notices
from app.services.reseller_bots import open_notify_bot_for_reseller
from app.services.panel_alert_notifications import (
    Signal,
    claim_signal,
    clear_signal,
    failure_signals,
    release_signal,
    update_signal,
)
from app.services.service_panel_presence import missing_signals, scan_panel_presence
from app.services.ssl_certs import public_panel_base_url

logger = logging.getLogger(__name__)

BUTTON_LABEL = "باز کردن در پنل"
SEND_PAUSE_SECONDS = 0.3
LOOPBACK_HOSTS = frozenset({"", "127.0.0.1", "localhost", "::1"})


async def _panel_base_url() -> str:
    """Address staff open the panel at: PUBLIC_BASE_URL when it is https, else the panel's own https or http+IP."""
    configured = str(get_settings().public_base_url or "").strip().rstrip("/")
    if configured.startswith("https://"):
        return configured
    # The fallback may look up the server's public IP over the network, which blocks.
    base = (await asyncio.to_thread(public_panel_base_url)).strip().rstrip("/")
    host = urlsplit(base).hostname or ""
    if not base.startswith(("https://", "http://")) or host in LOOPBACK_HOSTS:
        return ""
    return base


async def _markup(signal: Signal) -> InlineKeyboardMarkup | None:
    base = await _panel_base_url()
    if not base:
        return None
    label = signal.button_label or BUTTON_LABEL
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=label, url=base + signal.path)]])


async def announce(bot: Bot, session: AsyncSession, signal: Signal) -> None:
    """Send one signal if its state says it is new; forget it when nobody received it.

    The new alert replaces the previous one of its kind in each chat; an alert that clears
    removes its last message.
    """
    if signal.count <= 0:
        if await clear_signal(session, signal):
            await _clear_alert(bot, session, signal)
        return
    if not await claim_signal(session, signal):
        return
    try:
        delivered = await _dispatch_dual_notify(
            bot, session, signal.notify_key, signal.text,
            markup=await _markup(signal), ticket_reseller_id=signal.shop_id,
            replace_key=alert_replace_key(signal.alert),
        )
    except (TelegramAPIError, OSError, TimeoutError):
        logger.warning("panel alert delivery failed alert=%s shop=%s", signal.alert, signal.shop_id, exc_info=True)
        delivered = 0
    if not delivered:
        await release_signal(session, signal)
    await asyncio.sleep(SEND_PAUSE_SECONDS)


async def _clear_alert(bot: Bot, session: AsyncSession, signal: Signal) -> None:
    """Remove the last message of a cleared alert, from the bot that sent it."""
    send_bot, should_close = (bot, False)
    if signal.shop_id is not None:
        send_bot, should_close = await open_notify_bot_for_reseller(session, int(signal.shop_id))
        if send_bot is None:
            return
    try:
        await clear_notices(session, send_bot, alert_replace_key(signal.alert))
    finally:
        if should_close:
            await send_bot.session.close()


async def run_panel_alert_notifications(bot: Bot) -> None:
    try:
        async with SessionLocal() as session:
            from app.services.updates import check_github_update

            try:
                signal = update_signal(await check_github_update(force=False))
            except Exception:  # noqa: BLE001 - GitHub being unreachable must not stop the other alerts
                logger.warning("panel alerts: update check failed", exc_info=True)
                signal = None
            if signal is not None:
                await announce(bot, session, signal)
            for failure in await failure_signals(session):
                await announce(bot, session, failure)
            await scan_panel_presence(session)
            for missing in await missing_signals(session):
                await announce(bot, session, missing)
    except Exception:  # noqa: BLE001 - a failed batch is logged and retried on the next tick
        logger.exception("panel alert notification batch failed")
