"""The shop charge ledger: what a shop pays the Owner for each of its orders.

Order of a charged delivery (new service, renewal or add-on):

1. ``reserve_charge`` writes the order's ``reseller_order_charges`` row and debits the shop's
   platform wallet in one commit, before any panel call. The row is unique per order, so a
   repeated or concurrent reservation reuses it and the wallet is debited once.
2. The caller makes the panel call.
3. ``settle_charge`` on success; ``refund_charge`` only when the panel definitely did not apply
   the change; ``review_charge`` when the outcome is unknown. A retry reuses a reserved or
   reviewed charge; only a refunded one is taken again, as the next ``attempt``.

Every transition is an atomic status claim (``UPDATE ... WHERE status IN (...)``), so running a
step twice moves the money once.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import BotUser, ResellerOrderCharge, ResellerProfile
from app.services.jalali_month import current_month_key
from app.services.reseller_pricing import discount_standing, reseller_cost
from app.services.wallet import credit_wallet, debit_wallet

logger = logging.getLogger(__name__)

RESERVED = "reserved"
SETTLED = "settled"
REFUNDED = "refunded"
REVIEW = "review"
OPEN_STATUSES = (RESERVED, REVIEW)
KIND_NEW = "new"
KIND_RENEW = "renew"
KIND_ADDON = "addon"
REVIEW_PAGE_LIMIT = 50
# A reservation this old belongs to a delivery that crashed; the Owner decides it like a review.
STALE_RESERVATION = timedelta(minutes=30)
SHOP_MISSING = "فروشگاه این سفارش یافت نشد یا غیرفعال است"
SHORTFALL_MESSAGE = "موجودی کیف پول فروشگاه برای این فروش کافی نیست"


class ResellerWalletShortfall(ValueError):
    """The shop's wallet cannot cover its cost; nothing was debited and no panel call was made."""

    def __init__(self, reseller_id: int, needed: int) -> None:
        super().__init__(SHORTFALL_MESSAGE)
        self.reseller_id = int(reseller_id)
        self.needed = int(needed)


@dataclass(frozen=True, slots=True)
class ChargeSubject:
    """What one order sells, priced at the Owner's list price (already times the quantity)."""

    kind: str
    list_amount: int
    plan_id: int | None = None
    addon_pack_id: int | None = None
    quantity: int = 1


def _wallet_key(order_id: int, attempt: int) -> str:
    base = f"reseller-charge:{int(order_id)}"
    return base if attempt == 1 else f"{base}#{int(attempt)}"


def _refund_key(order_id: int, attempt: int) -> str:
    base = f"reseller-refund:{int(order_id)}"
    return base if attempt == 1 else f"{base}#{int(attempt)}"


async def charge_for_order(session: AsyncSession, order_id: int) -> ResellerOrderCharge | None:
    return await session.scalar(select(ResellerOrderCharge).where(ResellerOrderCharge.order_id == int(order_id)))


async def _active_profile(session: AsyncSession, reseller_id: int) -> ResellerProfile:
    profile = await session.scalar(select(ResellerProfile).where(ResellerProfile.user_id == int(reseller_id)))
    if profile is None or not profile.is_active:
        raise ValueError(SHOP_MISSING)
    return profile


async def quote_charge(session: AsyncSession, reseller_id: int, subject: ChargeSubject) -> tuple[int, int]:
    """``(percent, cost)`` the shop would pay for ``subject`` right now."""
    profile = await _active_profile(session, reseller_id)
    percent = (await discount_standing(session, profile)).percent
    return percent, reseller_cost(int(subject.list_amount), percent)


def _fill(charge: ResellerOrderCharge, subject: ChargeSubject, *, percent: int, cost: int) -> None:
    charge.kind = subject.kind
    charge.plan_id = subject.plan_id
    charge.addon_pack_id = subject.addon_pack_id
    charge.quantity = int(subject.quantity)
    charge.list_amount = int(subject.list_amount)
    charge.percent = int(percent)
    charge.charged_amount = int(cost)
    charge.status = RESERVED
    charge.month_key = current_month_key()
    charge.resolved_at = None
    charge.refund_idempotency_key = None
    charge.wallet_idempotency_key = _wallet_key(int(charge.order_id), int(charge.attempt))


async def _debit(session: AsyncSession, charge: ResellerOrderCharge) -> None:
    if int(charge.charged_amount) <= 0:
        return
    shop_user = await session.get(BotUser, int(charge.reseller_id))
    if shop_user is None:
        raise ValueError(SHOP_MISSING)
    try:
        await debit_wallet(
            session, shop_user, int(charge.charged_amount), f"هزینهٔ فروش سفارش #{int(charge.order_id)}",
            shop_id=None, commit=False, idempotency_key=charge.wallet_idempotency_key,
        )
    except ValueError as exc:
        raise ResellerWalletShortfall(int(charge.reseller_id), int(charge.charged_amount)) from exc


async def _take_again(session: AsyncSession, refunded: ResellerOrderCharge) -> bool:
    """Claim a refunded charge back to reserved as the next attempt; False when someone else did."""
    claimed = await session.execute(
        update(ResellerOrderCharge)
        .where(
            ResellerOrderCharge.id == int(refunded.id),
            ResellerOrderCharge.status == REFUNDED,
            ResellerOrderCharge.attempt == int(refunded.attempt),
        )
        .values(attempt=ResellerOrderCharge.attempt + 1, status=RESERVED)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        return False
    await session.refresh(refunded)
    return True


async def _write_reservation(
    session: AsyncSession, *, order_id: int, reseller_id: int, subject: ChargeSubject,
    previous: ResellerOrderCharge | None,
) -> ResellerOrderCharge | None:
    """Inside the caller's savepoint: the charge row and its debit. None when another attempt won."""
    percent, cost = await quote_charge(session, reseller_id, subject)
    if previous is not None:
        if not await _take_again(session, previous):
            return None
        charge = previous
    else:
        charge = ResellerOrderCharge(order_id=int(order_id), reseller_id=int(reseller_id), attempt=1)
        session.add(charge)
    _fill(charge, subject, percent=percent, cost=cost)
    await session.flush()
    await _debit(session, charge)
    return charge


async def reserve_charge(
    session: AsyncSession, *, order_id: int, reseller_id: int, subject: ChargeSubject
) -> ResellerOrderCharge:
    """Take the shop's cost for one order before the panel call; commits.

    Returns the order's existing reserved, reviewed or settled charge unchanged. Raises
    ``ResellerWalletShortfall`` (nothing written) when the wallet cannot cover the cost.
    """
    existing = await charge_for_order(session, order_id)
    if existing is not None and existing.status != REFUNDED:
        return existing
    try:
        async with session.begin_nested():
            charge = await _write_reservation(
                session, order_id=order_id, reseller_id=reseller_id, subject=subject, previous=existing
            )
    except IntegrityError:
        charge = None
    if charge is None:
        # A concurrent reservation of the same order won (only the savepoint rolled back);
        # the winner's commit holds the one debit.
        winner = await charge_for_order(session, order_id)
        if winner is None or winner.status == REFUNDED:
            raise ValueError("رزرو هزینهٔ فروشگاه انجام نشد؛ دوباره تلاش کنید")
        return winner
    await session.commit()
    return charge


async def _claim(
    session: AsyncSession, order_id: int, *, allowed: tuple[str, ...], values: dict[str, object],
    attempt: int | None = None,
) -> bool:
    conditions = [ResellerOrderCharge.order_id == int(order_id), ResellerOrderCharge.status.in_(allowed)]
    if attempt is not None:
        conditions.append(ResellerOrderCharge.attempt == int(attempt))
    result = await session.execute(
        update(ResellerOrderCharge)
        .where(*conditions)
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


async def settle_charge(session: AsyncSession, order_id: int, *, commit: bool = True) -> bool:
    """The panel applied the order: the charge counts toward this month's total. False when not open.

    ``commit=False`` joins the caller's transaction (the one that seals the order).
    """
    settled = await _claim(
        session, order_id, allowed=OPEN_STATUSES,
        values={"status": SETTLED, "month_key": current_month_key(), "resolved_at": datetime.now(timezone.utc)},
    )
    if commit:
        await session.commit()
    return settled


async def review_charge(session: AsyncSession, order_id: int) -> bool:
    """The panel outcome is unknown: keep the money for a retry or the Owner's decision."""
    moved = await _claim(session, order_id, allowed=(RESERVED,), values={"status": REVIEW})
    await session.commit()
    return moved


async def refund_charge(
    session: AsyncSession, order_id: int, *, reason: str, allowed: tuple[str, ...] = (RESERVED,)
) -> bool:
    """The panel definitely did not apply the order: return the shop's money once; commits.

    Only a reserved charge is refunded by delivery code; the Owner may also refund a reviewed one.
    """
    charge = await charge_for_order(session, order_id)
    if charge is None:
        return False
    key = _refund_key(int(order_id), int(charge.attempt))
    # Pinned to the attempt read above, so the key and amount always match the refunded debit.
    claimed = await _claim(
        session, order_id, allowed=allowed, attempt=int(charge.attempt),
        values={"status": REFUNDED, "refund_idempotency_key": key, "resolved_at": datetime.now(timezone.utc)},
    )
    if not claimed:
        return False
    amount = int(charge.charged_amount)
    shop_user = await session.get(BotUser, int(charge.reseller_id)) if amount > 0 else None
    if shop_user is not None:
        # Commits the claim and the credit together; the key makes a replay a no-op.
        await credit_wallet(session, shop_user, amount, (reason or "")[:200], shop_id=None, idempotency_key=key)
    else:
        await session.commit()
    return True


def _owner_open_clause(now: datetime):
    """Charges the Owner decides: in review, or reserved long ago by a delivery that never finished."""
    stale = now - STALE_RESERVATION
    return or_(
        ResellerOrderCharge.status == REVIEW,
        and_(ResellerOrderCharge.status == RESERVED, ResellerOrderCharge.updated_at <= stale),
    )


async def list_review_charges(
    session: AsyncSession, *, limit: int = REVIEW_PAGE_LIMIT, now: datetime | None = None
) -> list[ResellerOrderCharge]:
    """Charges waiting for the Owner's decision, newest first (all shops)."""
    bounded = max(1, min(int(limit), REVIEW_PAGE_LIMIT))
    rows = await session.scalars(
        select(ResellerOrderCharge)
        .where(_owner_open_clause(now or datetime.now(timezone.utc)))
        .order_by(ResellerOrderCharge.id.desc())
        .limit(bounded)
    )
    return list(rows.all())


@dataclass(frozen=True, slots=True)
class ReviewChargeView:
    """A charge waiting for the Owner, with the name of the shop it belongs to."""

    charge: ResellerOrderCharge
    shop_name: str


async def review_charge_views(
    session: AsyncSession, *, limit: int = REVIEW_PAGE_LIMIT, now: datetime | None = None
) -> list[ReviewChargeView]:
    """``list_review_charges`` with every shop's name read in one query."""
    charges = await list_review_charges(session, limit=limit, now=now)
    shop_ids = {int(charge.reseller_id) for charge in charges}
    names: dict[int, str] = {}
    if shop_ids:
        rows = await session.execute(
            select(BotUser.id, BotUser.full_name, BotUser.username).where(BotUser.id.in_(shop_ids))
        )
        names = {int(user_id): name or username or f"#{user_id}" for user_id, name, username in rows}
    return [ReviewChargeView(charge, names.get(int(charge.reseller_id), f"#{charge.reseller_id}")) for charge in charges]


def review_charge_payload(view: ReviewChargeView) -> dict[str, object]:
    charge = view.charge
    return {
        "id": int(charge.id),
        "order_id": charge.order_id,
        "reseller_id": int(charge.reseller_id),
        "reseller_name": view.shop_name,
        "kind": charge.kind,
        "status": charge.status,
        "list_amount": int(charge.list_amount),
        "percent": int(charge.percent),
        "charged_amount": int(charge.charged_amount),
        "created_at": charge.created_at.isoformat() if charge.created_at else None,
    }


async def count_review_charges(session: AsyncSession, *, now: datetime | None = None) -> int:
    return int(
        await session.scalar(
            select(func.count()).select_from(ResellerOrderCharge).where(
                _owner_open_clause(now or datetime.now(timezone.utc))
            )
        )
        or 0
    )


async def resolve_review_charge(
    session: AsyncSession, charge_id: int, *, applied: bool, now: datetime | None = None
) -> bool:
    """The Owner checked the panel: settle (it was applied) or refund (it was not).

    False when the charge is not waiting for the Owner (already resolved, or a fresh reservation
    whose delivery may still be running).
    """
    found = await session.scalar(
        select(ResellerOrderCharge.order_id).where(
            ResellerOrderCharge.id == int(charge_id), _owner_open_clause(now or datetime.now(timezone.utc))
        )
    )
    if found is None:
        return False
    order_id = int(found)
    if applied:
        return await settle_charge(session, order_id)
    return await refund_charge(
        session, order_id, reason=f"برگشت هزینهٔ سفارش #{order_id}", allowed=(REVIEW, RESERVED)
    )
