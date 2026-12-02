"""Tell a shop's owner that sales stopped because its wallet cannot pay the Owner.

At most one alert per shop every ``ALERT_INTERVAL_SECONDS``: the send is claimed with one
atomic upsert on the shop's settings row, so concurrent refusals send one message. The alert
runs as a background task with its own session, after the caller's work has committed.
"""

from __future__ import annotations

import asyncio
import logging
import time

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ResellerSetting
from app.db.session import SessionLocal
from app.services.reseller_wallet import send_reseller_notice

logger = logging.getLogger(__name__)

ALERT_SETTING_KEY = "sales_blocked_alert_at"
ALERT_INTERVAL_SECONDS = 30 * 60
STAMP_WIDTH = 12
SALES_BLOCKED_TEXT = (
    "⛔️ <b>فروش فروشگاه شما متوقف شد</b>\n"
    "موجودی کیف پول شما برای هزینهٔ سفارش‌های مشتریان کافی نیست. "
    "تا کیف پول را شارژ نکنید، خرید، تمدید و بستهٔ افزودنی در فروشگاه انجام نمی‌شود؛ "
    "سفارش‌های پرداخت‌شده پس از شارژ دوباره قابل تحویل‌اند."
)

# Tasks stay referenced until they finish so they are not garbage collected.
_pending: set[asyncio.Task[None]] = set()


def _stamp(seconds: int) -> str:
    return f"{max(0, int(seconds)):0{STAMP_WIDTH}d}"


async def claim_alert_slot(session: AsyncSession, reseller_id: int, *, now: int | None = None) -> bool:
    """True when no alert went to this shop in the last interval; records this one. Commits."""
    current = int(time.time()) if now is None else int(now)
    stamp = _stamp(current)
    statement = (
        pg_insert(ResellerSetting)
        .values(reseller_user_id=int(reseller_id), key=ALERT_SETTING_KEY, value=stamp)
        .on_conflict_do_update(
            constraint="uq_reseller_setting",
            set_={"value": stamp},
            where=ResellerSetting.value < _stamp(current - ALERT_INTERVAL_SECONDS),
        )
        .returning(ResellerSetting.id)
    )
    claimed = (await session.execute(statement)).scalar_one_or_none()
    await session.commit()
    return claimed is not None


async def send_sales_blocked_alert(reseller_id: int) -> None:
    # Own session: the caller's session may be mid-request or already closed.
    async with SessionLocal() as session:
        try:
            if await claim_alert_slot(session, reseller_id):
                await send_reseller_notice(session, reseller_id, SALES_BLOCKED_TEXT)
        except Exception:  # noqa: BLE001 - the alert is best effort; the refusal already happened
            logger.warning("sales blocked alert failed shop=%s", reseller_id, exc_info=True)


def schedule_sales_blocked_alert(reseller_id: int) -> None:
    """Send the alert in the background; nothing happens outside an event loop."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    task = loop.create_task(send_sales_blocked_alert(int(reseller_id)), name="shop-sales-blocked-alert")
    _pending.add(task)
    task.add_done_callback(_pending.discard)
