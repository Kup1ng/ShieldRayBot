"""Ranked charts of the finance tab: top plans, customers and shops, and the split by plan category.

Each list is a GROUP BY query run once per sort (by amount, by count) and cut with LIMIT, over the
same filtered orders as the other charts; unless a status is picked, only sales (delivered) count.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.db.models import BotUser, Order, Plan, PlanCategory
from app.services.finance_analytics_filters import OTHER_LABEL, SALES_STATUSES, ChartFilters, ChartScope, order_clauses
from app.services.finance_panel import FinanceAccess

TOP_LIMIT = 10
SHOP_LIMIT = 12
CATEGORY_LIMIT = 8
CATEGORY_SCAN_LIMIT = 100
NO_PLAN_LABEL = "بدون پلن"
NO_CATEGORY_LABEL = "بدون دسته"
PLATFORM_SHOP_LABEL = "فروشگاه اصلی"


def _rank_item(row: Any, label: str) -> dict[str, Any]:
    """A ranked row ``(key, ..., count, amount)`` as the JSON the screen draws."""
    key, count, amount = row[0], row[-2], row[-1]
    return {"id": int(key) if key is not None else None, "label": label, "count": int(count or 0), "amount": int(amount or 0)}


def _ranked(rows: Sequence[Any], label: Callable[[Any], str]) -> list[dict[str, Any]]:
    return [_rank_item(row, label(row)) for row in rows]


def _rank_payload(by_amount: list[dict[str, Any]], by_count: list[dict[str, Any]]) -> dict[str, Any]:
    return {"type": "rank", "by_amount": by_amount, "by_count": by_count, "has_data": bool(by_amount or by_count)}


async def _top(session: AsyncSession, query: Select[Any], limit: int) -> tuple[list[Any], list[Any]]:
    """The same grouped query ordered by amount and by count."""
    count, amount = func.count(), func.coalesce(func.sum(Order.amount), 0)
    by_amount = (await session.execute(query.add_columns(count, amount).order_by(amount.desc(), count.desc()).limit(limit))).all()
    by_count = (await session.execute(query.add_columns(count, amount).order_by(count.desc(), amount.desc()).limit(limit))).all()
    return list(by_amount), list(by_count)


async def plans_chart(session: AsyncSession, filters: ChartFilters, _access: FinanceAccess) -> dict[str, Any]:
    query = (
        select(Order.plan_id, Plan.name)
        .select_from(Order)
        .outerjoin(Plan, Plan.id == Order.plan_id)
        .where(*order_clauses(filters, default_statuses=SALES_STATUSES))
        .group_by(Order.plan_id, Plan.name)
    )
    by_amount, by_count = await _top(session, query, TOP_LIMIT)

    def label(row: Any) -> str:
        return str(row[1] or NO_PLAN_LABEL)

    return _rank_payload(_ranked(by_amount, label), _ranked(by_count, label))


async def customers_chart(session: AsyncSession, filters: ChartFilters, _access: FinanceAccess) -> dict[str, Any]:
    query = (
        select(Order.user_id, BotUser.full_name, BotUser.username)
        .select_from(Order)
        .join(BotUser, BotUser.id == Order.user_id)
        .where(*order_clauses(filters, default_statuses=SALES_STATUSES))
        .group_by(Order.user_id, BotUser.full_name, BotUser.username)
    )
    by_amount, by_count = await _top(session, query, TOP_LIMIT)

    def label(row: Any) -> str:
        return str(row[1] or row[2] or f"#{row[0]}")

    return _rank_payload(_ranked(by_amount, label), _ranked(by_count, label))


async def shops_chart(session: AsyncSession, filters: ChartFilters, _access: FinanceAccess) -> dict[str, Any]:
    """Sales per shop, the platform included; the Owner's shop choice does not narrow a comparison."""
    every_shop = ChartFilters(
        window=filters.window,
        scope=ChartScope(all_shops=True, shop_id=None, owner_view=True),
        plan_id=filters.plan_id,
        category_id=filters.category_id,
        method=filters.method,
        status=filters.status,
        customer=filters.customer,
    )
    owner = aliased(BotUser)
    query = (
        select(Order.reseller_id, owner.full_name, owner.username)
        .select_from(Order)
        .outerjoin(owner, owner.id == Order.reseller_id)
        .where(*order_clauses(every_shop, default_statuses=SALES_STATUSES))
        .group_by(Order.reseller_id, owner.full_name, owner.username)
    )
    by_amount, by_count = await _top(session, query, SHOP_LIMIT)

    def label(row: Any) -> str:
        if row[0] is None:
            return PLATFORM_SHOP_LABEL
        return str(row[1] or row[2] or f"#{row[0]}")

    return _rank_payload(_ranked(by_amount, label), _ranked(by_count, label))


async def categories_chart(session: AsyncSession, filters: ChartFilters, _access: FinanceAccess) -> dict[str, Any]:
    """Sales split by plan category; past the first few, the rest share «سایر»."""
    count, amount = func.count(), func.coalesce(func.sum(Order.amount), 0)
    rows = (
        await session.execute(
            select(Plan.category_id, PlanCategory.name, count, amount)
            .select_from(Order)
            .outerjoin(Plan, Plan.id == Order.plan_id)
            .outerjoin(PlanCategory, PlanCategory.id == Plan.category_id)
            .where(*order_clauses(filters, default_statuses=SALES_STATUSES))
            .group_by(Plan.category_id, PlanCategory.name)
            .order_by(amount.desc(), count.desc())
            .limit(CATEGORY_SCAN_LIMIT)
        )
    ).all()
    items = _ranked(rows, lambda row: str(row[1] or NO_CATEGORY_LABEL))
    head, rest = items[: CATEGORY_LIMIT - 1], items[CATEGORY_LIMIT - 1:]
    if len(rest) == 1:
        head, rest = items, []
    if rest:
        head.append({"id": None, "label": OTHER_LABEL, "count": sum(i["count"] for i in rest), "amount": sum(i["amount"] for i in rest)})
    return {"type": "split", "rows": head, "count": sum(i["count"] for i in items), "amount": sum(i["amount"] for i in items), "has_data": bool(items)}
