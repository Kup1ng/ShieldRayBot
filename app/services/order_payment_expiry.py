"""Unfinished receipt payments (orders and wallet top-ups): when they run out, and closing them.

A payment that only the customer's receipt can settle (card to card, a shop's own gateway link,
crypto) is unfinished while it is pending without a receipt. It runs out
``UNFINISHED_PAYMENT_TTL`` after it was started; a crypto payment follows its own quote instead
(``crypto_quote_expires_at``) when it has one. Card to card shows no countdown: customers often
copy the card, transfer, and come back later through a new purchase or top-up.

Closing an order payment: the payment is claimed as ``rejected`` without a receipt (the Mini App
reads it as «expired»). When the order never had a receipt or a payment, it is then deleted with
its payments in the same transaction, through the order purge (``delete_unfinished_order``),
which first claims it as cancelled and frees its discount or gift code, loyalty discount, trial
claim and unsold custom plan, and clears the references other rows keep (funnel events, code
uses, automations). An order the purge must keep (a random-discount amount still protected, an
open gateway checkout on another payment) is cancelled through ``cancel_order`` instead and stays
as a cancelled row. An order that had a receipt, a payment or another live payment is never
deleted: only the unfinished payment closes, and the order is cancelled only while it is unpaid
with nothing else live.

Closing a top-up: it has no order, so the claimed payment row itself is deleted with its
references (``delete_closed_topup``) in the same transaction, or kept as rejected when the purge
must keep it. The wallet is never touched: a top-up credits the purse only when it is approved,
and a closed one can no longer be approved.

At the open-payment limits (Mini App purchase, wallet top-up), ``make_open_payment_room`` closes
the customer's overdue payments and then the oldest unfinished ones instead of refusing.

Payments a provider settles are never closed here, because the money may already have moved:
an online gateway (PSP) checkout and a card-auto payment carry the provider marker as their
receipt id, and PSP, BezanBeCard and Stars are outside the receipt methods, so the claim below
never matches them.

Concurrency: the close is one conditional UPDATE (pending, no receipt, past the deadline)
checked through its result, on the same row a receipt upload (``attach_receipt``) and an
approval (``approve_payment``) claim, so whichever commits first wins and the other finds
nothing to claim. An order row is then locked before its other payments are checked, so no new
payment can be opened on it until the close has committed.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime, timedelta, timezone
from enum import Enum

from sqlalchemy import ColumnElement, and_, or_, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Order, OrderStatus, Payment, PaymentMethod, PaymentStatus
from app.services.db_safe import rollback_quiet
from app.services.order_purge import delete_closed_topup, delete_unfinished_order
from app.services.orders import cancel_order

logger = logging.getLogger(__name__)

UNFINISHED_PAYMENT_TTL = timedelta(minutes=60)
# Settled only by the customer's receipt; nothing else can tell whether the money moved.
EXPIRING_METHODS = frozenset({PaymentMethod.CARD.value, PaymentMethod.GATEWAY.value, PaymentMethod.CRYPTO.value})
EXPIRED_PAYMENT_MESSAGE = "مهلت این پرداخت تمام شده است؛ اگر مبلغ را واریز کرده‌اید رسید را برای پشتیبانی بفرستید"
NOTE_EXPIRED = "expired: unfinished payment deadline"
NOTE_MADE_ROOM = "cancelled: closed for a newer payment"
# The sweep closes at most SWEEP_BATCH * SWEEP_MAX_BATCHES payments per run; the rest wait a run.
SWEEP_BATCH = 100
SWEEP_MAX_BATCHES = 5
# Overdue payments of one customer closed when room is made; older leftovers are the sweep's.
ROOM_OVERDUE_SCAN = 20
_LIVE_STATUSES = (PaymentStatus.PENDING.value, PaymentStatus.APPROVED.value)
# A payment in these states means money was sent or taken for the order: it is never deleted.
_PAID_STATUSES = (PaymentStatus.APPROVED.value, PaymentStatus.VOIDED.value)
_DELETABLE_ORDER_STATUSES = frozenset({OrderStatus.PENDING.value, OrderStatus.AWAITING_RECEIPT.value})


class _Outcome(Enum):
    NOT_CLOSED = "not_closed"
    CLOSED = "closed"
    # The purge kept the row and rolled back: close again, keeping it instead of deleting.
    KEEP_ROW = "keep_row"


def _aware(value: datetime | None) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _is_receipt_payment(payment: Payment) -> bool:
    return (bool(payment.is_wallet_topup) or bool(payment.order_id)) and payment.method in EXPIRING_METHODS


def _deadline(payment: Payment) -> datetime | None:
    """When this open payment runs out; None for a payment that never runs out this way."""
    if not _is_receipt_payment(payment):
        return None
    if payment.status != PaymentStatus.PENDING.value or payment.receipt_file_id:
        return None
    quote_end = _aware(payment.crypto_quote_expires_at)
    if payment.method == PaymentMethod.CRYPTO.value and quote_end is not None:
        return quote_end
    created = _aware(payment.created_at)
    return created + UNFINISHED_PAYMENT_TTL if created else None


def is_overdue(payment: Payment, now: datetime | None = None) -> bool:
    deadline = _deadline(payment)
    return deadline is not None and deadline <= (now or datetime.now(timezone.utc))


def _overdue_clause(now: datetime) -> ColumnElement[bool]:
    """Past the deadline at ``now``: a quoted crypto payment by its quote, everything else 60 minutes after it started."""
    quoted = and_(Payment.method == PaymentMethod.CRYPTO.value, Payment.crypto_quote_expires_at.is_not(None))
    return or_(
        and_(quoted, Payment.crypto_quote_expires_at <= now),
        and_(~quoted, Payment.created_at <= now - UNFINISHED_PAYMENT_TTL),
    )


def unfinished_payment_filter(*, overdue_at: datetime | None = None) -> list[ColumnElement[bool]]:
    """Open order payments and top-ups that wait for a receipt; with ``overdue_at``, only those past their deadline."""
    conditions = [
        Payment.status == PaymentStatus.PENDING.value,
        Payment.receipt_file_id.is_(None),
        or_(Payment.is_wallet_topup.is_(True), Payment.order_id.is_not(None)),
        Payment.method.in_(sorted(EXPIRING_METHODS)),
    ]
    if overdue_at is not None:
        conditions.append(_overdue_clause(overdue_at))
    return conditions


async def _has_other_live_payment(session: AsyncSession, order_id: int, payment_id: int) -> bool:
    other = await session.scalar(
        select(Payment.id)
        .where(Payment.order_id == order_id, Payment.id != payment_id, Payment.status.in_(_LIVE_STATUSES))
        .limit(1)
    )
    return other is not None


async def _ever_receipted_or_paid(session: AsyncSession, order_id: int) -> bool:
    """A receipt or a payment ever reached this order: its rows are history and stay."""
    found = await session.scalar(
        select(Payment.id)
        .where(
            Payment.order_id == order_id,
            or_(Payment.receipt_file_id.is_not(None), Payment.status.in_(_PAID_STATUSES)),
        )
        .limit(1)
    )
    return found is not None


async def _cancel_or_keep(session: AsyncSession, order: Order, *, payment_id: int, note: str) -> None:
    try:
        # Commits the payment claim together with the cancel and its releases.
        await cancel_order(session, order, note=note)
    except ValueError:
        # Refused before writing anything (paid, delivered, a linked service): close only the payment.
        logger.info("unfinished payment %s closed; order %s left as it is", payment_id, order.id)
        await session.commit()


async def _settle_order(session: AsyncSession, order_id: int, payment_id: int, *, note: str, may_delete: bool) -> _Outcome:
    """After the payment claim: delete the unfinished order, or cancel it, or leave it; commits."""
    order = await session.scalar(
        select(Order).where(Order.id == order_id).with_for_update().execution_options(populate_existing=True)
    )
    if order is None or await _has_other_live_payment(session, order_id, payment_id):
        await session.commit()
        return _Outcome.CLOSED
    deletable = order.status in _DELETABLE_ORDER_STATUSES and not await _ever_receipted_or_paid(session, order_id)
    if may_delete and deletable:
        shop_id = int(order.reseller_id) if order.reseller_id else None
        if await delete_unfinished_order(session, order_id, shop_id=shop_id):
            return _Outcome.CLOSED
        await rollback_quiet(session)
        return _Outcome.KEEP_ROW
    await _cancel_or_keep(session, order, payment_id=payment_id, note=note)
    return _Outcome.CLOSED


async def _settle_topup(session: AsyncSession, payment_id: int, *, may_delete: bool) -> _Outcome:
    if may_delete:
        if await delete_closed_topup(session, payment_id):
            return _Outcome.CLOSED
        await rollback_quiet(session)
        return _Outcome.KEEP_ROW
    await session.commit()
    return _Outcome.CLOSED


async def _close(
    session: AsyncSession, payment_id: int, *, note: str, overdue_at: datetime | None, may_delete: bool
) -> _Outcome:
    claim = await session.execute(
        update(Payment)
        .where(Payment.id == int(payment_id), *unfinished_payment_filter(overdue_at=overdue_at))
        .values(status=PaymentStatus.REJECTED.value, review_note=note)
        .returning(Payment.order_id, Payment.is_wallet_topup)
        .execution_options(synchronize_session=False)
    )
    row = claim.one_or_none()
    if row is None:
        await rollback_quiet(session)
        return _Outcome.NOT_CLOSED
    order_id, is_topup = row
    if is_topup:
        return await _settle_topup(session, int(payment_id), may_delete=may_delete)
    return await _settle_order(session, int(order_id), int(payment_id), note=note, may_delete=may_delete)


async def close_unfinished_payment(
    session: AsyncSession, payment_id: int, *, note: str, overdue_at: datetime | None = None
) -> bool:
    """Close one unfinished payment and delete it (with its unfinished order); True only for the run that closed it.

    With ``overdue_at`` only a payment past its deadline at that moment is closed. A paid,
    delivering or delivered order is never changed, and no wallet is credited or debited.
    Everything commits before this returns.
    """
    outcome = await _close(session, payment_id, note=note, overdue_at=overdue_at, may_delete=True)
    if outcome is _Outcome.KEEP_ROW:
        logger.info("unfinished payment %s: rows kept instead of deleted", payment_id)
        outcome = await _close(session, payment_id, note=note, overdue_at=overdue_at, may_delete=False)
    return outcome is _Outcome.CLOSED


async def expire_if_overdue(session: AsyncSession, payment: Payment, *, now: datetime | None = None) -> bool:
    """Close this payment when it is past its deadline (a cheap lazy check); True when this call closed it.

    The payment row may be gone afterwards: read what you need from it before calling.
    """
    now = now or datetime.now(timezone.utc)
    if not is_overdue(payment, now):
        return False
    return await close_unfinished_payment(session, int(payment.id), note=NOTE_EXPIRED, overdue_at=now)


def is_closed_unpaid(payment: Payment) -> bool:
    """A closed receipt payment that never got a receipt: expired, replaced or its order cancelled."""
    return (
        (bool(payment.is_wallet_topup) or bool(payment.order_id))
        and payment.status == PaymentStatus.REJECTED.value
        and not payment.receipt_file_id
    )


async def is_closed_or_gone(session: AsyncSession, payment_id: int) -> bool:
    """Read again: True when the payment was closed unpaid or deleted as unfinished."""
    fresh = await session.get(Payment, int(payment_id), populate_existing=True)
    return fresh is None or is_closed_unpaid(fresh)


async def closed_payment_notice(session: AsyncSession, payment: Payment) -> str | None:
    """The message for a receipt sent to an expired or closed unpaid payment, else None.

    An overdue payment is closed here first, so a receipt never reaches reviewers after the deadline.
    """
    if not _is_receipt_payment(payment):
        return None
    payment_id = int(payment.id)
    if await expire_if_overdue(session, payment) or await is_closed_or_gone(session, payment_id):
        return EXPIRED_PAYMENT_MESSAGE
    return None


async def _unfinished_ids(
    session: AsyncSession, scope: Sequence[ColumnElement[bool]], *, overdue_at: datetime | None, limit: int
) -> list[int]:
    rows = await session.scalars(
        select(Payment.id)
        .where(*scope, *unfinished_payment_filter(overdue_at=overdue_at))
        .order_by(Payment.id)
        .limit(limit)
    )
    return [int(payment_id) for payment_id in rows]


async def _close_quietly(session: AsyncSession, payment_id: int, *, note: str, overdue_at: datetime | None) -> bool:
    """A failed close is logged and skipped: the purchase goes on and the sweep tries again."""
    try:
        return await close_unfinished_payment(session, payment_id, note=note, overdue_at=overdue_at)
    except SQLAlchemyError:
        logger.warning("unfinished payment %s not closed", payment_id, exc_info=True)
        await rollback_quiet(session)
        return False


async def make_open_payment_room(
    session: AsyncSession,
    *,
    scope: Sequence[ColumnElement[bool]],
    open_count: Callable[[datetime], Awaitable[int]],
    limit: int,
) -> None:
    """Close the overdue payments in ``scope``, then the oldest unfinished ones, until one more fits under ``limit``.

    ``scope`` narrows to one customer and one shop or purse; ``open_count`` counts what the limit
    counts. Only card, gateway-link and crypto payments without a receipt are closed; an online
    gateway checkout may already be paid, so it is left to its settlement. When nothing can be
    closed the caller still goes on, and a warning is logged.
    """
    now = datetime.now(timezone.utc)
    for payment_id in await _unfinished_ids(session, scope, overdue_at=now, limit=ROOM_OVERDUE_SCAN):
        await _close_quietly(session, payment_id, note=NOTE_EXPIRED, overdue_at=now)
    excess = await open_count(now) - limit + 1
    if excess <= 0:
        return
    closed = 0
    for payment_id in await _unfinished_ids(session, scope, overdue_at=None, limit=excess):
        closed += int(await _close_quietly(session, payment_id, note=NOTE_MADE_ROOM, overdue_at=None))
    if closed < excess:
        logger.warning("open payment limit passed, nothing safe to close (only gateway checkouts open)")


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
    """Close every overdue unfinished payment (orders and top-ups) of every shop, in id-keyset pages; the number closed.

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
