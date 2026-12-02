"""What a shop pays the Owner: a discount percent off the Owner's list price.

The percent is the shop's fixed percent, or in level mode the highest Owner-defined level whose
monthly minimum the shop's settled purchases of this Jalali month (Asia/Tehran) reach. The cost
is ``list_price * (100 - percent) // 100`` in whole toman, rounded down.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ResellerDiscountLevel, ResellerOrderCharge, ResellerProfile
from app.services.jalali_month import month_key

MODE_LEVEL = "level"
MODE_FIXED = "fixed"
MAX_PERCENT = 100
MAX_LEVELS = 50
SETTLED = "settled"


@dataclass(frozen=True, slots=True)
class DiscountStanding:
    """A shop's percent right now and where it stands against the levels."""

    mode: str
    percent: int
    month_key: str
    monthly_total: int
    level_id: int | None = None
    level_title: str | None = None
    next_level_min: int | None = None
    next_level_percent: int | None = None


def reseller_cost(list_amount: int, percent: int) -> int:
    """The shop's cost for an Owner price: integer toman, rounded down."""
    if isinstance(list_amount, bool) or not isinstance(list_amount, int) or list_amount < 0:
        raise ValueError("مبلغ نامعتبر است")
    if isinstance(percent, bool) or not isinstance(percent, int) or not 0 <= percent <= MAX_PERCENT:
        raise ValueError("درصد تخفیف نامعتبر است")
    return list_amount * (MAX_PERCENT - percent) // MAX_PERCENT


async def list_levels(session: AsyncSession) -> list[ResellerDiscountLevel]:
    """Levels from the lowest minimum to the highest."""
    rows = await session.scalars(
        select(ResellerDiscountLevel).order_by(ResellerDiscountLevel.min_monthly_amount).limit(MAX_LEVELS)
    )
    return list(rows.all())


async def monthly_settled_total(session: AsyncSession, reseller_id: int, key: str) -> int:
    """Sum of Owner list prices of this shop's settled charges in one Jalali month."""
    total = await session.scalar(
        select(func.coalesce(func.sum(ResellerOrderCharge.list_amount), 0)).where(
            ResellerOrderCharge.reseller_id == int(reseller_id),
            ResellerOrderCharge.month_key == key,
            ResellerOrderCharge.status == SETTLED,
        )
    )
    return int(total or 0)


def standing_from_levels(
    levels: Sequence[ResellerDiscountLevel], *, total: int, key: str
) -> DiscountStanding:
    """Level mode: the highest level reached (0% when none) and the next one up."""
    reached = [level for level in levels if int(level.min_monthly_amount) <= total]
    upcoming = [level for level in levels if int(level.min_monthly_amount) > total]
    current = reached[-1] if reached else None
    following = upcoming[0] if upcoming else None
    return DiscountStanding(
        mode=MODE_LEVEL,
        percent=int(current.discount_percent) if current else 0,
        month_key=key,
        monthly_total=total,
        level_id=int(current.id) if current else None,
        level_title=current.title if current else None,
        next_level_min=int(following.min_monthly_amount) if following else None,
        next_level_percent=int(following.discount_percent) if following else None,
    )


async def discount_standing(
    session: AsyncSession, profile: ResellerProfile, *, now: datetime | None = None
) -> DiscountStanding:
    key = month_key(now or datetime.now(timezone.utc))
    total = await monthly_settled_total(session, int(profile.user_id), key)
    if profile.discount_mode == MODE_FIXED:
        percent = min(max(int(profile.discount_percent or 0), 0), MAX_PERCENT)
        return DiscountStanding(mode=MODE_FIXED, percent=percent, month_key=key, monthly_total=total)
    return standing_from_levels(await list_levels(session), total=total, key=key)
