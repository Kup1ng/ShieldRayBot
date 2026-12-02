"""Turn a customer or a shop off together with every panel service, and back on exactly as before.

Opening a hold saves everything it will change before the panel is called: the hold row (one open
hold per target and scope), the block or shop switch it flips, and the panel users it will turn
off, read from the local services in one statement. ``account_hold_runner`` then talks to the
panel user by user and can repeat any step after a timeout. Release turns back on only what the
hold turned off. Authorization is checked by the caller (``account_hold_access``); this module
trusts the target it is given.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AccountHold, AccountHoldItem, BotUser, BotUserShop, ResellerProfile, UserService
from app.services.account_hold_guard import OPEN_STATUSES
from app.services.db_safe import rollback_quiet
from app.services.shop_membership import ensure_member

logger = logging.getLogger(__name__)

KIND_CUSTOMER = "customer"
KIND_SHOP = "shop"
PLATFORM_SCOPE = 0
STATUS_APPLYING = "applying"
STATUS_HELD = "held"
STATUS_RELEASING = "releasing"
STATUS_RELEASED = "released"
REASON_MIN = 3
REASON_MAX = 255
ACTOR_MAX = 128

ALREADY_HELD = "این حساب از قبل غیرفعال است"
NOT_HELD = "این حساب غیرفعال نیست"
REASON_REQUIRED = f"علت غیرفعال‌سازی الزامی است (حداقل {REASON_MIN} کاراکتر)"


@dataclass(frozen=True, slots=True)
class HoldRequest:
    """Who asked and why; the target itself is resolved and authorized by the caller."""

    actor: str
    reason: str
    placed_by_shop_id: int = PLATFORM_SCOPE


def clean_reason(raw: object) -> str:
    reason = " ".join(str(raw or "").split())
    if len(reason) < REASON_MIN:
        raise ValueError(REASON_REQUIRED)
    return reason[:REASON_MAX]


async def open_hold_for(
    session: AsyncSession, *, kind: str, target_user_id: int, scope_shop_id: int
) -> AccountHold | None:
    return await session.scalar(
        select(AccountHold)
        .where(
            AccountHold.kind == kind,
            AccountHold.target_user_id == int(target_user_id),
            AccountHold.scope_shop_id == int(scope_shop_id),
            AccountHold.status.in_(OPEN_STATUSES),
        )
        .limit(1)
    )


async def _insert_hold(session: AsyncSession, hold: AccountHold) -> AccountHold:
    """Add the hold; a second open hold for the same target loses on the partial unique index."""
    session.add(hold)
    try:
        await session.flush()
    except IntegrityError as exc:
        await rollback_quiet(session)
        raise ValueError(ALREADY_HELD) from exc
    return hold


async def _set_customer_block(session: AsyncSession, customer: BotUser, scope_shop_id: int, *, blocked: bool) -> bool:
    """Set the block flag of the hold's scope; returns whether it was on before."""
    if scope_shop_id == PLATFORM_SCOPE:
        was_blocked = bool(customer.is_blocked)
        customer.is_blocked = blocked
        return was_blocked
    await ensure_member(session, int(customer.id), int(scope_shop_id))
    row = await session.scalar(
        select(BotUserShop)
        .where(BotUserShop.bot_user_id == int(customer.id), BotUserShop.shop_id == int(scope_shop_id))
        .with_for_update()
    )
    was_blocked = bool(row.is_blocked)
    row.is_blocked = blocked
    row.blocked_at = datetime.now(timezone.utc) if blocked else None
    if not blocked:
        row.blocked_reason = None
    return was_blocked


async def _record_services(session: AsyncSession, hold_id: int, *conditions: object) -> None:
    """Save the panel users of the matching live services as the hold's items, in one statement."""
    source = select(literal(int(hold_id)), UserService.pg_user_id, UserService.id).where(
        UserService.is_cancelled.is_(False),
        UserService.pg_user_id.is_not(None),
        *conditions,
    )
    await session.execute(
        insert(AccountHoldItem)
        .from_select(["hold_id", "pg_user_id", "service_id"], source)
        .on_conflict_do_nothing(constraint="uq_account_hold_items_user")
    )


async def open_customer_hold(
    session: AsyncSession, *, customer: BotUser, scope_shop_id: int, request: HoldRequest
) -> AccountHold:
    """Block the customer in ``scope_shop_id`` (0: account-wide) and save the services to turn off.

    A shop's hold covers only the services that shop sold. The caller commits, together with its
    audit record.
    """
    hold = await _insert_hold(
        session,
        AccountHold(
            kind=KIND_CUSTOMER, target_user_id=int(customer.id), scope_shop_id=int(scope_shop_id),
            status=STATUS_APPLYING, reason=request.reason, actor=request.actor[:ACTOR_MAX],
            placed_by_shop_id=int(request.placed_by_shop_id),
        ),
    )
    was_blocked = await _set_customer_block(session, customer, int(scope_shop_id), blocked=True)
    hold.restore_unblock = not was_blocked
    conditions: list[object] = [UserService.bot_user_id == int(customer.id)]
    if scope_shop_id != PLATFORM_SCOPE:
        conditions.append(UserService.shop_id == int(scope_shop_id))
    await _record_services(session, int(hold.id), *conditions)
    return hold


async def open_shop_hold(session: AsyncSession, *, profile: ResellerProfile, request: HoldRequest) -> AccountHold:
    """Switch the shop off and save every service it sold; the runner turns their panel users off.

    The caller commits, together with its audit record.
    """
    locked = await session.scalar(
        select(ResellerProfile).where(ResellerProfile.id == int(profile.id)).with_for_update()
    )
    shop_id = int(locked.user_id)
    hold = await _insert_hold(
        session,
        AccountHold(
            kind=KIND_SHOP, target_user_id=shop_id, scope_shop_id=shop_id, status=STATUS_APPLYING,
            restore_shop_active=bool(locked.is_active), reason=request.reason, actor=request.actor[:ACTOR_MAX],
            placed_by_shop_id=int(request.placed_by_shop_id),
        ),
    )
    locked.is_active = False
    await _record_services(session, int(hold.id), UserService.shop_id == shop_id)
    return hold


async def start_release(session: AsyncSession, hold: AccountHold) -> None:
    """Claim the hold for release and commit; refuses a hold that is no longer open."""
    claimed = await session.execute(
        update(AccountHold)
        .where(AccountHold.id == int(hold.id), AccountHold.status.in_((STATUS_APPLYING, STATUS_HELD)))
        .values(status=STATUS_RELEASING)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        await rollback_quiet(session)
        raise ValueError(NOT_HELD)
    await session.commit()


async def finish_customer_release(session: AsyncSession, hold: AccountHold) -> None:
    """Put the block flag back as it was before the hold (the caller commits)."""
    if not hold.restore_unblock:
        return
    customer = await session.get(BotUser, int(hold.target_user_id))
    if customer is not None:
        await _set_customer_block(session, customer, int(hold.scope_shop_id), blocked=False)


async def finish_shop_release(session: AsyncSession, hold: AccountHold) -> None:
    """Switch the shop back on when it was on before the hold (the caller commits)."""
    if not hold.restore_shop_active:
        return
    await session.execute(
        update(ResellerProfile)
        .where(ResellerProfile.user_id == int(hold.target_user_id))
        .values(is_active=True)
        .execution_options(synchronize_session=False)
    )


async def hold_progress(session: AsyncSession, hold_id: int) -> dict[str, int]:
    """Item counts by state, for the edit screens."""
    rows = await session.execute(
        select(AccountHoldItem.state, func.count())
        .where(AccountHoldItem.hold_id == int(hold_id))
        .group_by(AccountHoldItem.state)
    )
    return {str(state): int(count) for state, count in rows.all()}


async def sync_shop_bot(session: AsyncSession, shop_user_id: int) -> None:
    """Stop or start the shop's own bot to match its switch, after the commit that changed it."""
    # Deferred: the bot manager pulls in aiogram and the bot layer at import time.
    from app.services.reseller_bots import sync_reseller_bot_runtime

    profile = await session.scalar(select(ResellerProfile).where(ResellerProfile.user_id == int(shop_user_id)))
    if profile is None:
        return
    try:
        await sync_reseller_bot_runtime(profile)
    except (RuntimeError, OSError):
        logger.warning("account hold: shop bot %s could not be synced", shop_user_id, exc_info=True)
