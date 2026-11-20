"""The terms a shop sells under: set by the Owner (discount, plan scope, levels) and by the shop (prices).

The Owner sets each shop's discount mode and percent, which of the Owner's plans it sells, and the
monthly discount levels shared by all shops. A shop sets its own customer price per plan in its
scope. Every function takes the shop id from the caller's authenticated principal.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Plan, ResellerDiscountLevel, ResellerPlanTerm, ResellerProfile
from app.services.catalog_pricing import MAX_PRICE
from app.services.db_safe import rollback_quiet
from app.services.reseller_catalog import (
    SCOPE_ALL,
    SCOPE_SELECTED,
    assert_plan_in_shop_scope,
    shop_plan_clause,
    shop_sale_prices,
)
from app.services.reseller_pricing import (
    MAX_LEVELS,
    MAX_PERCENT,
    MODE_FIXED,
    MODE_LEVEL,
    DiscountStanding,
    discount_standing,
    list_levels,
    reseller_cost,
)
from app.services.wallet import get_wallet_balance

MAX_PLAN_ROWS = 200
MAX_SELECTED_PLANS = 500
MAX_LEVEL_TITLE = 64
MAX_LEVEL_AMOUNT = 10**12
SHOP_NOT_FOUND = "نماینده یافت نشد"
LEVEL_NOT_FOUND = "سطح تخفیف یافت نشد"
DUPLICATE_LEVEL = "سطحی با همین حداقل خرید ماهانه وجود دارد"
TOO_MANY_LEVELS = f"حداکثر {MAX_LEVELS} سطح تخفیف مجاز است"
INVALID_SALE_PRICE = "قیمت فروش باید عددی صحیح و مثبت باشد"


@dataclass(frozen=True, slots=True)
class TermsInput:
    discount_mode: str
    discount_percent: int
    plan_scope: str
    selected_plan_ids: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class LevelInput:
    title: str
    min_monthly_amount: int
    discount_percent: int


def _int_in(value: object, low: int, high: int, message: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(message)
    return value


def parse_terms(body: Mapping[str, Any]) -> TermsInput:
    mode = body.get("discount_mode")
    scope = body.get("plan_scope")
    if mode not in (MODE_LEVEL, MODE_FIXED):
        raise ValueError("نوع تخفیف نامعتبر است")
    if scope not in (SCOPE_ALL, SCOPE_SELECTED):
        raise ValueError("محدودهٔ پلن‌ها نامعتبر است")
    percent = _int_in(body.get("discount_percent", 0), 0, MAX_PERCENT, "درصد تخفیف باید بین ۰ تا ۱۰۰ باشد")
    raw_ids = body.get("selected_plan_ids", [])
    if not isinstance(raw_ids, list) or len(raw_ids) > MAX_SELECTED_PLANS:
        raise ValueError("فهرست پلن‌ها نامعتبر است")
    ids = tuple(sorted({_int_in(item, 1, 2**31 - 1, "شناسهٔ پلن نامعتبر است") for item in raw_ids}))
    return TermsInput(mode, percent, scope, ids)


def parse_level(body: Mapping[str, Any]) -> LevelInput:
    title = body.get("title")
    if not isinstance(title, str) or not 0 < len(title.strip()) <= MAX_LEVEL_TITLE:
        raise ValueError("عنوان سطح باید بین ۱ تا ۶۴ نویسه باشد")
    minimum = _int_in(body.get("min_monthly_amount"), 0, MAX_LEVEL_AMOUNT, "حداقل خرید ماهانه نامعتبر است")
    percent = _int_in(body.get("discount_percent"), 0, MAX_PERCENT, "درصد تخفیف باید بین ۰ تا ۱۰۰ باشد")
    return LevelInput(title.strip(), minimum, percent)


def checked_sale_price(value: object) -> int | None:
    """A sale price from a request: ``None`` clears it, otherwise an int in ``(0, MAX_PRICE]``."""
    if value is None:
        return None
    return _int_in(value, 1, MAX_PRICE, INVALID_SALE_PRICE)


async def _profile(session: AsyncSession, reseller_id: int) -> ResellerProfile:
    profile = await session.scalar(select(ResellerProfile).where(ResellerProfile.user_id == int(reseller_id)))
    if profile is None:
        raise LookupError(SHOP_NOT_FOUND)
    return profile


async def _owner_plans(session: AsyncSession) -> list[Plan]:
    rows = await session.scalars(
        select(Plan)
        .where(Plan.owner_reseller_id.is_(None), Plan.is_active.is_(True))
        .order_by(Plan.sort_order, Plan.id)
        .limit(MAX_PLAN_ROWS)
    )
    return list(rows.all())


async def _selected_ids(session: AsyncSession, reseller_id: int) -> set[int]:
    rows = await session.scalars(
        select(ResellerPlanTerm.plan_id).where(
            ResellerPlanTerm.reseller_id == int(reseller_id), ResellerPlanTerm.owner_selected.is_(True)
        ).limit(MAX_SELECTED_PLANS)
    )
    return {int(plan_id) for plan_id in rows.all()}


async def owner_terms_view(session: AsyncSession, reseller_id: int) -> dict[str, Any]:
    """The Owner's view of one shop's terms; raises ``LookupError`` for an unknown shop."""
    profile = await _profile(session, reseller_id)
    selected = await _selected_ids(session, reseller_id)
    standing = await discount_standing(session, profile)
    return {
        "reseller_id": int(reseller_id),
        "discount_mode": profile.discount_mode,
        "discount_percent": int(profile.discount_percent or 0),
        "plan_scope": profile.plan_scope,
        "selected_plan_ids": sorted(selected),
        "plans": [
            {
                "id": int(plan.id), "name": plan.name, "price": int(plan.price),
                "is_trial": bool(plan.is_trial), "selected": int(plan.id) in selected,
            }
            for plan in await _owner_plans(session)
        ],
        "standing": standing_payload(standing),
    }


async def _owner_plan_ids(session: AsyncSession, plan_ids: tuple[int, ...]) -> set[int]:
    if not plan_ids:
        return set()
    rows = await session.scalars(
        select(Plan.id).where(Plan.id.in_(plan_ids), Plan.owner_reseller_id.is_(None))
    )
    return {int(plan_id) for plan_id in rows.all()}


async def _write_selection(session: AsyncSession, reseller_id: int, plan_ids: set[int]) -> None:
    await session.execute(
        update(ResellerPlanTerm)
        .where(
            ResellerPlanTerm.reseller_id == int(reseller_id),
            ResellerPlanTerm.owner_selected.is_(True),
            ResellerPlanTerm.plan_id.not_in(plan_ids or {0}),
        )
        .values(owner_selected=False)
        .execution_options(synchronize_session=False)
    )
    existing = set(
        (await session.scalars(
            select(ResellerPlanTerm.plan_id).where(
                ResellerPlanTerm.reseller_id == int(reseller_id), ResellerPlanTerm.plan_id.in_(plan_ids or {0})
            )
        )).all()
    )
    if existing:
        await session.execute(
            update(ResellerPlanTerm)
            .where(ResellerPlanTerm.reseller_id == int(reseller_id), ResellerPlanTerm.plan_id.in_(existing))
            .values(owner_selected=True)
            .execution_options(synchronize_session=False)
        )
    session.add_all(
        ResellerPlanTerm(reseller_id=int(reseller_id), plan_id=plan_id, owner_selected=True)
        for plan_id in sorted(plan_ids - existing)
    )


async def update_owner_terms(session: AsyncSession, reseller_id: int, data: TermsInput) -> None:
    """Save the Owner's terms for one shop; commits. ``selected_plan_ids`` must be Owner plans."""
    profile = await _profile(session, reseller_id)
    owner_ids = await _owner_plan_ids(session, data.selected_plan_ids)
    if owner_ids != set(data.selected_plan_ids):
        raise ValueError("فقط پلن‌های فروش مالک قابل انتخاب‌اند")
    profile.discount_mode = data.discount_mode
    profile.discount_percent = data.discount_percent
    profile.plan_scope = data.plan_scope
    await _write_selection(session, reseller_id, owner_ids)
    try:
        await session.commit()
    except IntegrityError as exc:
        # A concurrent save created the same plan row; the caller may simply save again.
        await rollback_quiet(session)
        raise ValueError("ذخیرهٔ هم‌زمان؛ دوباره ذخیره کنید") from exc


def level_payload(level: ResellerDiscountLevel) -> dict[str, Any]:
    return {
        "id": int(level.id),
        "title": level.title,
        "min_monthly_amount": int(level.min_monthly_amount),
        "discount_percent": int(level.discount_percent),
    }


def standing_payload(standing: DiscountStanding) -> dict[str, Any]:
    return {
        "mode": standing.mode,
        "percent": standing.percent,
        "month_key": standing.month_key,
        "monthly_total": standing.monthly_total,
        "level_id": standing.level_id,
        "level_title": standing.level_title,
        "next_level_min": standing.next_level_min,
        "next_level_percent": standing.next_level_percent,
    }


async def levels_view(session: AsyncSession) -> list[dict[str, Any]]:
    return [level_payload(level) for level in await list_levels(session)]


async def _commit_level(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:
        await rollback_quiet(session)
        raise ValueError(DUPLICATE_LEVEL) from exc


async def create_level(session: AsyncSession, data: LevelInput) -> ResellerDiscountLevel:
    if len(await list_levels(session)) >= MAX_LEVELS:
        raise ValueError(TOO_MANY_LEVELS)
    level = ResellerDiscountLevel(
        title=data.title, min_monthly_amount=data.min_monthly_amount, discount_percent=data.discount_percent
    )
    session.add(level)
    await _commit_level(session)
    return level


async def get_level(session: AsyncSession, level_id: int) -> ResellerDiscountLevel:
    level = await session.get(ResellerDiscountLevel, int(level_id))
    if level is None:
        raise LookupError(LEVEL_NOT_FOUND)
    return level


async def update_level(session: AsyncSession, level_id: int, data: LevelInput) -> ResellerDiscountLevel:
    level = await get_level(session, level_id)
    level.title = data.title
    level.min_monthly_amount = data.min_monthly_amount
    level.discount_percent = data.discount_percent
    await _commit_level(session)
    return level


async def delete_level(session: AsyncSession, level_id: int) -> None:
    await session.delete(await get_level(session, level_id))
    await session.commit()


async def my_prices_view(session: AsyncSession, reseller_id: int) -> dict[str, Any]:
    """A shop's prices: each Owner plan in its scope with the Owner price, its cost now and its sale price."""
    profile = await _profile(session, reseller_id)
    standing = await discount_standing(session, profile)
    plans = list(
        (await session.scalars(
            select(Plan)
            .where(await shop_plan_clause(session, reseller_id), Plan.is_active.is_(True), Plan.is_trial.is_(False))
            .order_by(Plan.sort_order, Plan.id)
            .limit(MAX_PLAN_ROWS)
        )).all()
    )
    sale = await shop_sale_prices(session, reseller_id, plans)
    return {
        "plans": [_price_row(plan, sale[int(plan.id)], standing.percent) for plan in plans],
        "standing": standing_payload(standing),
        "wallet_balance": await get_wallet_balance(session, int(reseller_id), shop_id=None),
    }


def _price_row(plan: Plan, sale_price: int, percent: int) -> dict[str, Any]:
    return {
        "plan_id": int(plan.id),
        "name": plan.name,
        "duration_days": int(plan.duration_days or 0),
        "data_limit_gb": plan.data_limit_gb,
        "owner_price": int(plan.price),
        "my_cost": reseller_cost(int(plan.price), percent),
        "sale_price": sale_price,
        "is_custom_price": sale_price != int(plan.price),
    }


async def set_my_sale_price(session: AsyncSession, *, reseller_id: int, plan_id: int, sale_price: object) -> int | None:
    """Set or clear (``None``) this shop's price for one in-scope Owner plan; commits."""
    price = checked_sale_price(sale_price)
    plan = await session.get(Plan, int(plan_id))
    if plan is None or not plan.is_active or plan.is_trial:
        raise LookupError("پلن یافت نشد")
    await assert_plan_in_shop_scope(session, reseller_id, plan)
    term = await session.scalar(
        select(ResellerPlanTerm).where(
            ResellerPlanTerm.reseller_id == int(reseller_id), ResellerPlanTerm.plan_id == int(plan.id)
        )
    )
    if term is None:
        term = ResellerPlanTerm(reseller_id=int(reseller_id), plan_id=int(plan.id))
        session.add(term)
    term.sale_price = price
    try:
        await session.commit()
    except IntegrityError as exc:
        await rollback_quiet(session)
        raise ValueError("ذخیرهٔ هم‌زمان؛ دوباره ذخیره کنید") from exc
    return price
