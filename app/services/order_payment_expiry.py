"""The completion deadline of an unfinished order payment, and closing it.

An order payment that only the customer's receipt can settle (card to card, a shop's own
gateway link, crypto) stays open for ``UNFINISHED_PAYMENT_TTL`` after it was started. Still
pending without a receipt after that, it is closed the way every unpaid payment is closed
(status ``rejected`` without a receipt, which the Mini App reads as «expired»), and its order
is cancelled through ``cancel_order``, which also frees the order's discount or gift code,
loyalty discount, trial claim and unsold custom plan. A Mini App purchase can also close the
customer's oldest unfinished payment early to stay within the open-payment limit.

Payments a provider settles are never closed here, because the money may already have moved:
an online gateway (PSP) checkout and a card-auto payment carry the provider marker as their
receipt id, and PSP, BezanBeCard and Stars are outside the receipt methods, so the claim below
never matches them; their own settlement polls finish or age them out. Wallet top-ups keep
their own rules.

Concurrency: the close is one conditional UPDATE (pending, no receipt) checked through its
result, on the same row a receipt upload (``attach_receipt``) and an approval
(``approve_payment``) claim, so whichever commits first wins and the other finds nothing to
claim. The order row is then locked before its other payments are checked, so no new payment
can be opened on it until the cancel has committed.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Order, Payment, PaymentStatus
from app.services.db_safe import rollback_quiet
from app.services.numbers import to_fa_digits
from app.services.orders import cancel_order
from app.services.wallet_topup import RECEIPT_PAYMENT_METHODS

logger = logging.getLogger(__name__)

UNFINISHED_PAYMENT_TTL = timedelta(hours=2)
# Settled only by the customer's receipt; nothing else can tell whether the money moved.
EXPIRING_METHODS = RECEIPT_PAYMENT_METHODS
EXPIRED_PAYMENT_MESSAGE = "مهلت این پرداخت تمام شده است؛ اگر مبلغ را واریز کرده‌اید رسید را برای پشتیبانی بفرستید"
NOTE_EXPIRED = "expired: unfinished payment deadline"
NOTE_MADE_ROOM = "cancelled: closed for a newer purchase"
# The sweep closes at most SWEEP_BATCH * SWEEP_MAX_BATCHES payments per run; the rest wait a run.
SWEEP_BATCH = 100
SWEEP_MAX_BATCHES = 5
_LIVE_STATUSES = (PaymentStatus.PENDING.value, PaymentStatus.APPROVED.value)
_DISPLAY_ZONE = ZoneInfo("Asia/Tehran")


def _aware(value: datetime | None) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def payment_deadline(payment: Payment) -> datetime | None:
    """When this open order payment expires; None for a payment that never expires this way."""
    # getattr: the bot also passes the lighter payment records its handlers build.
    if getattr(payment, "is_wallet_topup", False) or not getattr(payment, "order_id", None):
        return None
    if getattr(payment, "method", None) not in EXPIRING_METHODS or getattr(payment, "receipt_file_id", None):
        return None
    if getattr(payment, "status", None) != PaymentStatus.PENDING.value:
        return None
    created = _aware(getattr(payment, "created_at", None))
    return created + UNFINISHED_PAYMENT_TTL if created else None


def is_overdue(payment: Payment, now: datetime | None = None) -> bool:
    deadline = payment_deadline(payment)
    return deadline is not None and deadline <= (now or datetime.now(timezone.utc))


def deadline_note(payment: Payment) -> str:
    """The bot's line under the card, gateway or wallet details; "" when the payment does not expire."""
    deadline = payment_deadline(payment)
    if deadline is None:
        return ""
    clock = to_fa_digits(deadline.astimezone(_DISPLAY_ZONE).strftime("%H:%M"))
    return f"\n⏳ تا ساعت {clock} برای پرداخت و ارسال رسید فرصت دارید."


def unfinished_payment_filter(*, overdue_at: datetime | None = None) -> list[ColumnElement[bool]]:
    """Open order payments that wait for a receipt; with ``overdue_at``, only those past their deadline then."""
    conditions = [
        Payment.status == PaymentStatus.PENDING.value,
        Payment.receipt_file_id.is_(None),
        Payment.is_wallet_topup.is_(False),
        Payment.order_id.is_not(None),
        Payment.method.in_(sorted(EXPIRING_METHODS)),
    ]
    if overdue_at is not None:
        conditions.append(Payment.created_at <= overdue_at - UNFINISHED_PAYMENT_TTL)
    return conditions


async def _has_other_live_payment(session: AsyncSession, order_id: int, payment_id: int) -> bool:
    other = await session.scalar(
        select(Payment.id)
        .where(Payment.order_id == order_id, Payment.id != payment_id, Payment.status.in_(_LIVE_STATUSES))
        .limit(1)
    )
    return other is not None


async def close_unfinished_payment(
    session: AsyncSession, payment_id: int, *, note: str, overdue_at: datetime | None = None
) -> bool:
    """Close one unfinished order payment and cancel its order; True only for the run that closed it.

    With ``overdue_at`` only a payment past its deadline at that moment is closed. The order is
    cancelled only while it is unpaid and has no other live payment; a paid, delivering or
    delivered order is never changed. Everything commits before this returns.
    """
    claim = await session.execute(
        update(Payment)
        .where(Payment.id == int(payment_id), *unfinished_payment_filter(overdue_at=overdue_at))
        .values(status=PaymentStatus.REJECTED.value, review_note=note)
        .returning(Payment.order_id)
        .execution_options(synchronize_session=False)
    )
    order_id = claim.scalar_one_or_none()
    if order_id is None:
        await rollback_quiet(session)
        return False
    order = await session.scalar(
        select(Order).where(Order.id == order_id).with_for_update().execution_options(populate_existing=True)
    )
    if order is not None and not await _has_other_live_payment(session, int(order_id), int(payment_id)):
        try:
            # Commits the payment claim together with the cancel and its releases.
            await cancel_order(session, order, note=note)
            return True
        except ValueError:
            # Refused before writing anything (paid, delivered, a linked service): close only the payment.
            logger.info("unfinished payment %s closed; order %s left as it is", payment_id, order_id)
    await session.commit()
    return True


async def expire_if_overdue(session: AsyncSession, payment: Payment, *, now: datetime | None = None) -> bool:
    """Close this payment when it is past its deadline (a cheap lazy check); True when it is closed now."""
    now = now or datetime.now(timezone.utc)
    if not is_overdue(payment, now):
        return False
    await close_unfinished_payment(session, int(payment.id), note=NOTE_EXPIRED, overdue_at=now)
    await session.refresh(payment)
    return payment.status != PaymentStatus.PENDING.value


def is_closed_unpaid(payment: Payment) -> bool:
    """A closed order payment that never got a receipt: expired, replaced or its order cancelled."""
    return (
        not payment.is_wallet_topup
        and bool(payment.order_id)
        and payment.status == PaymentStatus.REJECTED.value
        and not payment.receipt_file_id
    )


async def closed_payment_notice(session: AsyncSession, payment: Payment) -> str | None:
    """The message for a receipt sent to an expired or closed unpaid order payment, else None.

    An overdue payment is closed here first, so a receipt never reaches reviewers after the deadline.
    """
    await expire_if_overdue(session, payment)
    return EXPIRED_PAYMENT_MESSAGE if is_closed_unpaid(payment) else None


async def _overdue_page(session: AsyncSession, *, after_id: int, now: datetime, limit: int) -> list[int]:
    rows = await session.scalars(
        select(Payment.id)
        .where(*unfinished_payment_filter(overdue_at=now), Payment.id > after_id)
        .order_by(Payment.id)
        .limit(limit)
    )
    return [int(payment_id) for payment_id in rows]


async def expire_overdue_payments(
    session: AsyncSession, *, now: datetime | None = None, batch: int = SWEEP_BATCH,
    max_batches: int = SWEEP_MAX_BATCHES,
) -> int:
    """Close every overdue unfinished order payment of every shop, in id-keyset pages; the number closed.

    Each payment is its own unit of work: one that fails is logged and the sweep goes on.
    """
    now = now or datetime.now(timezone.utc)
    closed = 0
    after_id = 0
    for _ in range(max_batches):
        page = await _overdue_page(session, after_id=after_id, now=now, limit=batch)
        await session.commit()
        for payment_id in page:
            try:
                closed += int(await close_unfinished_payment(session, payment_id, note=NOTE_EXPIRED, overdue_at=now))
            except Exception:  # noqa: BLE001 - one bad row must not stop the sweep; it is retried next run
                logger.exception("unfinished payment expiry failed payment=%s", payment_id)
                await rollback_quiet(session)
        if len(page) < batch:
            break
        after_id = page[-1]
    return closed
