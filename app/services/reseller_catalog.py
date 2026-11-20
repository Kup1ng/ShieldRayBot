"""Which of the Owner's plans and add-on packs a shop sells, and at what customer price.

A shop has no catalog of its own: it sells the Owner's active plans in its scope (all of them,
or the ones the Owner selected) at its own sale price, which defaults to the Owner's price.
The Owner's trial plans follow the same scope, so the Owner decides per shop whether it offers one.
Add-on packs are the Owner's, at the Owner's pack price, for services of in-scope plans.
"""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import ColumnElement, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Plan, ResellerPlanTerm, ResellerProfile, ServiceAddonPack

SCOPE_ALL = "all"
SCOPE_SELECTED = "selected"
PLAN_NOT_IN_SCOPE = "این پلن در فروشگاه شما قابل فروش نیست"
PACK_NOT_IN_SCOPE = "این بسته در این فروشگاه قابل فروش نیست"


async def shop_profile(session: AsyncSession, reseller_id: int) -> ResellerProfile | None:
    return await session.scalar(select(ResellerProfile).where(ResellerProfile.user_id == int(reseller_id)))


async def shop_plan_scope(session: AsyncSession, reseller_id: int) -> str:
    """``all`` or ``selected``; a shop without a profile sells nothing (``selected`` with no rows)."""
    scope = await session.scalar(
        select(ResellerProfile.plan_scope).where(ResellerProfile.user_id == int(reseller_id))
    )
    return SCOPE_ALL if scope == SCOPE_ALL else SCOPE_SELECTED


def _selected_plan_ids(reseller_id: int):
    return select(ResellerPlanTerm.plan_id).where(
        ResellerPlanTerm.reseller_id == int(reseller_id), ResellerPlanTerm.owner_selected.is_(True)
    )


async def shop_plan_clause(session: AsyncSession, reseller_id: int) -> ColumnElement[bool]:
    """SQL condition for the Owner's plans this shop may sell (activity is the caller's filter)."""
    owner_plan = Plan.owner_reseller_id.is_(None)
    if await shop_plan_scope(session, reseller_id) == SCOPE_ALL:
        return owner_plan
    return and_(owner_plan, Plan.id.in_(_selected_plan_ids(reseller_id)))


async def is_plan_in_shop_scope(session: AsyncSession, reseller_id: int, plan: Plan | None) -> bool:
    if plan is None or plan.owner_reseller_id is not None:
        return False
    if await shop_plan_scope(session, reseller_id) == SCOPE_ALL:
        return True
    selected = await session.scalar(
        select(ResellerPlanTerm.id).where(
            ResellerPlanTerm.reseller_id == int(reseller_id),
            ResellerPlanTerm.plan_id == int(plan.id),
            ResellerPlanTerm.owner_selected.is_(True),
        )
    )
    return selected is not None


async def is_pack_in_shop_scope(session: AsyncSession, reseller_id: int, pack: ServiceAddonPack | None) -> bool:
    """An Owner pack; one tied to a plan is sold only when that plan is in the shop's scope."""
    if pack is None or pack.owner_reseller_id is not None:
        return False
    if pack.plan_id is None:
        return True
    return await is_plan_in_shop_scope(session, reseller_id, await session.get(Plan, int(pack.plan_id)))


async def assert_plan_in_shop_scope(session: AsyncSession, reseller_id: int, plan: Plan | None) -> None:
    if not await is_plan_in_shop_scope(session, reseller_id, plan):
        raise ValueError(PLAN_NOT_IN_SCOPE)


async def assert_pack_in_shop_scope(session: AsyncSession, reseller_id: int, pack: ServiceAddonPack | None) -> None:
    if not await is_pack_in_shop_scope(session, reseller_id, pack):
        raise ValueError(PACK_NOT_IN_SCOPE)


async def shop_sale_prices(session: AsyncSession, reseller_id: int, plans: Iterable[Plan]) -> dict[int, int]:
    """``plan_id -> customer price`` in this shop: its own sale price, else the Owner's price."""
    by_id = {int(plan.id): int(plan.price) for plan in plans}
    if not by_id:
        return {}
    rows = await session.execute(
        select(ResellerPlanTerm.plan_id, ResellerPlanTerm.sale_price).where(
            ResellerPlanTerm.reseller_id == int(reseller_id),
            ResellerPlanTerm.plan_id.in_(list(by_id)),
            ResellerPlanTerm.sale_price.is_not(None),
        )
    )
    for plan_id, price in rows.all():
        by_id[int(plan_id)] = int(price)
    return by_id


async def shop_sale_price(session: AsyncSession, reseller_id: int, plan: Plan) -> int:
    return (await shop_sale_prices(session, reseller_id, [plan]))[int(plan.id)]


async def sellable_plan_clause(session: AsyncSession, shop_id: int | None) -> ColumnElement[bool]:
    """Plans a customer may buy in this context: the platform's own, or the shop's scope of them."""
    if shop_id is None:
        return Plan.owner_reseller_id.is_(None)
    return await shop_plan_clause(session, int(shop_id))


def sellable_pack_clause() -> ColumnElement[bool]:
    """Packs are always the Owner's; a shop's scope of plan-bound packs is checked at purchase."""
    return ServiceAddonPack.owner_reseller_id.is_(None)


async def is_sellable_plan(session: AsyncSession, shop_id: int | None, plan: Plan | None) -> bool:
    if plan is None:
        return False
    if shop_id is None:
        return plan.owner_reseller_id is None
    return await is_plan_in_shop_scope(session, int(shop_id), plan)


async def is_sellable_pack(session: AsyncSession, shop_id: int | None, pack: ServiceAddonPack | None) -> bool:
    if pack is None:
        return False
    if shop_id is None:
        return pack.owner_reseller_id is None
    return await is_pack_in_shop_scope(session, int(shop_id), pack)


async def in_scope_plan_ids(session: AsyncSession, reseller_id: int, plan_ids: Iterable[int]) -> set[int]:
    """The ids among ``plan_ids`` that are Owner plans in this shop's scope (one or two queries)."""
    wanted = {int(plan_id) for plan_id in plan_ids}
    if not wanted:
        return set()
    clause = await shop_plan_clause(session, reseller_id)
    rows = await session.scalars(select(Plan.id).where(Plan.id.in_(wanted), clause))
    return {int(plan_id) for plan_id in rows.all()}
