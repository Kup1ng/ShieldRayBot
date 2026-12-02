"""Close a paid order that never got a service: refund it, record a manual delivery, or close it.

Such an order sits in «تحویل ناموفق» as «گیرکرده». Every action claims the order with one atomic
UPDATE (status paid/delivering, not delivered yet, not touched for a while), so pressing twice, or
two admins at once, changes it once; the refund and the status change are one transaction. The
retry job (paid_order_recovery) uses the same refund when it gives up.

Renewal and add-on orders are closed here too. A refund is refused only when the panel may
already have applied the change (an attempt with an unknown outcome); those can still be closed
without moving money.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    BotUser,
    DeliveryFailure,
    Order,
    OrderStatus,
    delivered_stamp,
    Payment,
    PaymentStatus,
)
from app.services.customer_notice_buttons import customer_notice_markup
from app.services.delivery_recovery_policy import missing_delivery_clause
from app.services.orders import is_mutation_order_note
from app.services.payer_notify import notify_payer
from app.services.reseller_charges import REFUNDED as CHARGE_REFUNDED, charge_for_order, settle_charge
from app.services.shop_scope import assert_order_retry_in_scope
from app.services.wallet import credit_wallet

logger = logging.getLogger(__name__)

AUTO_REFUND_ACTOR = "auto-retry"
SHOP_CHARGE_OPEN = (
    "هزینهٔ فروشگاه برای این سفارش هنوز باز یا در انتظار تصمیم است؛ بازگشت خودکار انجام نشد. "
    "سفارش و هزینهٔ فروشگاه را دستی بررسی کنید"
)
STALE_AFTER = timedelta(minutes=10)
STUCK_STATUSES = (OrderStatus.PAID.value, OrderStatus.DELIVERING.value)
ORDER_NOT_FOUND = "سفارش پیدا نشد"
NOT_STUCK = "این سفارش دیگر گیرکرده نیست یا همین حالا در حال تحویل است؛ چند دقیقه بعد دوباره امتحان کنید"
MUTATION_MAY_BE_APPLIED = (
    "آخرین تلاشِ اعمال این تمدید یا بسته نتیجهٔ نامعلومی داشت و شاید در پاسارگارد اعمال شده باشد؛ "
    "بازگشت وجه انجام نشد. سرویس را در پنل بررسی کنید و بعد «تحویل دستی انجام شد» یا «بستن بدون بازگشت وجه» را بزنید"
)


@dataclass(frozen=True, slots=True)
class Resolution:
    order_id: int
    user_id: int
    refunded: int
    shop_id: int | None


async def _load(session: AsyncSession, staff: dict, order_id: int) -> Order:
    order = await session.get(Order, int(order_id))
    if order is None:
        raise ValueError(ORDER_NOT_FOUND)
    assert_order_retry_in_scope(staff, order)
    return order


def mutation_may_be_applied(order: Order) -> bool:
    """A renewal or add-on whose last panel write may have gone through."""
    if not is_mutation_order_note(order.note):
        return False
    if order.service_mutation_pending:
        return True
    try:
        snapshot = json.loads(order.renewal_snapshot) if order.renewal_snapshot else None
    except ValueError:
        return True
    return isinstance(snapshot, dict) and bool(snapshot.get("target"))


def _assert_refund_safe(order: Order) -> None:
    if mutation_may_be_applied(order):
        raise ValueError(MUTATION_MAY_BE_APPLIED)


async def _claim(session: AsyncSession, order: Order, new_status: str, now: datetime) -> None:
    await _claim_where(
        session, order, new_status, now,
        Order.status.in_(STUCK_STATUSES), Order.updated_at <= now - STALE_AFTER,
    )


async def _claim_where(session: AsyncSession, order: Order, new_status: str, now: datetime, *conditions) -> None:
    result = await session.execute(
        update(Order)
        .where(
            Order.id == int(order.id),
            missing_delivery_clause(),
            *conditions,
        )
        # A closed renewal or add-on no longer blocks other changes to its service.
        .values(status=new_status, service_mutation_pending=False, **delivered_stamp(new_status, now=now)),
        execution_options={"synchronize_session": False},
    )
    if result.rowcount != 1:
        await session.rollback()
        raise ValueError(NOT_STUCK)


async def _approved_payments(session: AsyncSession, order_id: int) -> list[Payment]:
    rows = await session.scalars(
        select(Payment).where(
            Payment.order_id == int(order_id),
            Payment.status == PaymentStatus.APPROVED.value,
            Payment.is_wallet_topup.is_(False),
        ).order_by(Payment.id)
    )
    return list(rows.all())


async def _close_failures(session: AsyncSession, order_id: int, now: datetime) -> None:
    await session.execute(
        update(DeliveryFailure)
        .where(DeliveryFailure.order_id == int(order_id), DeliveryFailure.resolved_at.is_(None))
        .values(resolved_at=now),
        execution_options={"synchronize_session": False},
    )


def _note(payment: Payment | None, text: str) -> None:
    if payment is not None:
        payment.review_note = f"{(payment.review_note or '').strip()} | {text}".strip(" |")[:2000]


async def cancel_and_refund(session: AsyncSession, staff: dict, order_id: int, *, actor: str, now: datetime | None = None) -> Resolution:
    """Cancel the order and return what was paid for it to the customer's wallet (once)."""
    now = now or datetime.now(timezone.utc)
    order = await _load(session, staff, order_id)
    return await _refund_claimed(
        session, order, actor=actor, now=now,
        claim=lambda: _claim(session, order, OrderStatus.CANCELLED.value, now),
    )


async def _assert_shop_charge_settled_back(session: AsyncSession, order: Order) -> None:
    """The automatic refund needs the shop's charge returned already (or none): certain nothing reached the panel.

    A charge still reserved or under review means the panel outcome is in doubt, so a person decides.
    """
    if not order.reseller_id:
        return
    charge = await charge_for_order(session, int(order.id))
    if charge is not None and charge.status != CHARGE_REFUNDED:
        raise ValueError(SHOP_CHARGE_OPEN)


async def refund_undelivered_order(session: AsyncSession, order: Order, *, now: datetime) -> Resolution:
    """Automatic refund after the retry job gave up: same checks and ledger as the staff refund.

    The claim needs the order still PAID (a DELIVERING one may be mid-write) and no panel
    write in doubt; it is atomic, so a staff action or a second job run changes it once.
    """
    await _assert_shop_charge_settled_back(session, order)
    return await _refund_claimed(
        session, order, actor=AUTO_REFUND_ACTOR, now=now,
        claim=lambda: _claim_where(
            session, order, OrderStatus.CANCELLED.value, now,
            Order.status == OrderStatus.PAID.value, Order.service_mutation_pending.is_(False),
        ),
    )


async def _refund_claimed(
    session: AsyncSession, order: Order, *, actor: str, now: datetime, claim: Callable[[], Awaitable[None]],
) -> Resolution:
    order_id = int(order.id)
    _assert_refund_safe(order)
    user_id, shop_id = int(order.user_id), (int(order.reseller_id) if order.reseller_id else None)
    payments = await _approved_payments(session, order_id)
    amount = sum(max(0, int(p.amount or 0)) for p in payments)
    await claim()
    if amount > 0:
        user = await session.get(BotUser, user_id)
        if user is None:
            await session.rollback()
            raise ValueError(ORDER_NOT_FOUND)
        await credit_wallet(session, user, amount, f"بازگشت وجه سفارش #{int(order_id)} (تحویل انجام نشد)", shop_id=shop_id, commit=False)
    _note(payments[-1] if payments else None, f"refunded {amount} to wallet by {actor}")
    await _close_failures(session, order_id, now)
    await session.commit()
    logger.info("stuck order %s cancelled and refunded amount=%s by=%s", order_id, amount, actor)
    return Resolution(order_id=int(order_id), user_id=user_id, refunded=amount, shop_id=shop_id)


async def mark_delivered_manually(session: AsyncSession, staff: dict, order_id: int, *, actor: str, now: datetime | None = None) -> Resolution:
    """Record that the admin delivered the service by hand; no money moves."""
    now = now or datetime.now(timezone.utc)
    order = await _load(session, staff, order_id)
    user_id, shop_id = int(order.user_id), (int(order.reseller_id) if order.reseller_id else None)
    payments = await _approved_payments(session, order_id)
    await _claim(session, order, OrderStatus.DELIVERED.value, now)
    # The customer has the service, so a shop charge this order left open is earned.
    await settle_charge(session, int(order_id), commit=False)
    _note(payments[-1] if payments else None, f"delivered manually, confirmed by {actor}")
    await _close_failures(session, order_id, now)
    await session.commit()
    logger.info("stuck order %s marked delivered manually by=%s", order_id, actor)
    return Resolution(order_id=int(order_id), user_id=user_id, refunded=0, shop_id=shop_id)


async def close_without_refund(session: AsyncSession, staff: dict, order_id: int, *, actor: str, now: datetime | None = None) -> Resolution:
    """Cancel the order and take it off the list without moving money (already settled elsewhere)."""
    now = now or datetime.now(timezone.utc)
    order = await _load(session, staff, order_id)
    user_id, shop_id = int(order.user_id), (int(order.reseller_id) if order.reseller_id else None)
    payments = await _approved_payments(session, order_id)
    await _claim(session, order, OrderStatus.CANCELLED.value, now)
    _note(payments[-1] if payments else None, f"closed without refund by {actor}")
    await _close_failures(session, order_id, now)
    await session.commit()
    logger.info("stuck order %s closed without refund by=%s", order_id, actor)
    return Resolution(order_id=int(order_id), user_id=user_id, refunded=0, shop_id=shop_id)


@dataclass(frozen=True, slots=True)
class StuckReason:
    kind: str  # «خرید» / «تمدید» / ...
    reason: str
    can_refund: bool


def _order_kind(note: str) -> str:
    if note.startswith("renew:"):
        return "تمدید"
    if note.startswith("svc_addon:"):
        return "بستهٔ افزودنی"
    return "خرید سرویس"


def _reason_text(order: Order) -> str:
    note = (order.note or "").strip()
    if is_mutation_order_note(note):
        if mutation_may_be_applied(order):
            return "آخرین تلاش برای اعمال در پاسارگارد نتیجهٔ نامعلومی داشت"
        if order.service_id is None:
            return "سرویسی که باید تمدید یا افزوده شود دیگر وجود ندارد (حذف یا لغو شده)"
        return "پرداخت شده ولی هنوز در پاسارگارد اعمال نشده است (مثلاً پنل در دسترس نبود)"
    if order.status == OrderStatus.DELIVERING.value:
        return "ساخت سرویس شروع شد ولی تمام نشد"
    return "پرداخت شده ولی سرویسی ساخته نشد"


async def describe_stuck_orders(session: AsyncSession, orders: list[Order]) -> dict[int, StuckReason]:
    """Plain reason, kind and refund availability per stuck order."""
    _ = session
    return {
        int(order.id): StuckReason(
            kind=_order_kind((order.note or "").strip()),
            reason=_reason_text(order),
            can_refund=not mutation_may_be_applied(order),
        )
        for order in orders
    }


async def count_still_stuck(session: AsyncSession, order_ids: list[int]) -> int:
    """How many of these orders are still paid without a service (they stay in the stuck list)."""
    if not order_ids:
        return 0
    return int(
        await session.scalar(
            select(func.count()).select_from(Order).where(
                Order.id.in_([int(i) for i in order_ids]), Order.status.in_(STUCK_STATUSES), missing_delivery_clause()
            )
        )
        or 0
    )


REFUND_NOTICE_TITLE = "↩️ بازگشت وجه"


async def tell_customer_refunded(session: AsyncSession, result: Resolution) -> None:
    """Tell the customer that a cancelled stuck order returned money to the wallet."""
    if result.refunded <= 0:
        return
    await notify_payer(
        session, result.user_id, title=REFUND_NOTICE_TITLE,
        body=f"سفارش #{result.order_id} به‌دلیل انجام‌نشدن تحویل لغو شد و {result.refunded:,} به کیف پول شما برگشت.",
        shop_id=result.shop_id,
        reply_markup=customer_notice_markup(wallet=True, support=True),
    )
