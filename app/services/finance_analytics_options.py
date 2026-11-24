"""Choices of the finance charts tab: which charts the staff member may load and what the filters offer.

A shop's staff are offered only the plans and categories that appear in their own shop's orders,
and no shop list; the Owner gets every plan, category and shop. The customer lookup names a customer
only when they belong to the staff member's shop.
"""

from __future__ import annotations

import logging
from datetime import datetime, time, timedelta
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import BotUser, Order, Plan, PlanCategory, ResellerProfile
from app.services.dashboard_trend import TEHRAN
from app.services.db_safe import rollback_quiet
from app.services.finance_analytics import CHART_FAILED, ChartUnavailableError
from app.services.finance_analytics_filters import (
    DEFAULT_RANGE_DAYS,
    MAX_RANGE_DAYS,
    METHOD_LABELS,
    RANGE_DAYS,
    STATUS_LABELS,
    ChartScope,
    allowed_charts,
    chart_scope,
    customer_ids,
    normalize_customer,
    tehran_today,
)
from app.services.finance_panel import finance_access
from app.services.shop_membership import shop_member_clause

PLAN_OPTION_LIMIT = 200
CATEGORY_OPTION_LIMIT = 100
SHOP_OPTION_LIMIT = 300
NO_ACCESS = "دسترسی ندارید"

logger = logging.getLogger(__name__)


def _shop_plan_ids(scope: ChartScope, since: datetime) -> Select[Any]:
    """Plans sold in one shop since ``since``: what a shop's staff may filter by."""
    return select(Order.plan_id).where(
        scope.column_clause(Order.reseller_id), Order.created_at >= since, Order.plan_id.is_not(None)
    )


async def _plan_options(session: AsyncSession, scope: ChartScope, since: datetime) -> list[dict[str, Any]]:
    query = select(Plan.id, Plan.name).order_by(Plan.sort_order, Plan.id).limit(PLAN_OPTION_LIMIT)
    if not scope.owner_view:
        query = query.where(Plan.id.in_(_shop_plan_ids(scope, since)))
    return [{"id": str(plan_id), "label": str(name or f"#{plan_id}")} for plan_id, name in (await session.execute(query)).all()]


async def _category_options(session: AsyncSession, scope: ChartScope, since: datetime) -> list[dict[str, Any]]:
    query = select(PlanCategory.id, PlanCategory.name).order_by(PlanCategory.sort_order, PlanCategory.id).limit(CATEGORY_OPTION_LIMIT)
    if not scope.owner_view:
        query = query.where(PlanCategory.id.in_(select(Plan.category_id).where(Plan.id.in_(_shop_plan_ids(scope, since)))))
    return [{"id": str(category_id), "label": str(name or f"#{category_id}")} for category_id, name in (await session.execute(query)).all()]


async def _shop_options(session: AsyncSession) -> list[dict[str, Any]]:
    rows = (
        await session.execute(
            select(ResellerProfile.user_id, BotUser.full_name, BotUser.username, ResellerProfile.bot_username)
            .join(BotUser, BotUser.id == ResellerProfile.user_id)
            .order_by(ResellerProfile.user_id)
            .limit(SHOP_OPTION_LIMIT)
        )
    ).all()
    return [
        {"id": str(shop_id), "label": str(full_name or username or bot_username or f"#{shop_id}")}
        for shop_id, full_name, username, bot_username in rows
    ]


async def _filter_choices(session: AsyncSession, scope: ChartScope, since: datetime) -> dict[str, list[dict[str, Any]]]:
    try:
        return {
            "shops": await _shop_options(session) if scope.owner_view else [],
            "plans": await _plan_options(session, scope, since),
            "categories": await _category_options(session, scope, since),
        }
    except SQLAlchemyError as exc:
        logger.warning("finance chart filter choices failed", exc_info=True)
        await rollback_quiet(session)
        raise ChartUnavailableError(CHART_FAILED) from exc


async def charts_overview(session: AsyncSession, staff: dict, *, now: datetime | None = None) -> dict[str, Any]:
    """The charts the staff member may load and the choices of every filter."""
    access = finance_access(staff)
    charts = allowed_charts(access)
    if not charts:
        raise PermissionError(NO_ACCESS)
    scope = await chart_scope(session, staff, None)
    today = tehran_today(now)
    since = datetime.combine(today - timedelta(days=MAX_RANGE_DAYS), time.min, TEHRAN)
    return {
        "charts": sorted(charts),
        "owner_view": scope.owner_view,
        "ranges": list(RANGE_DAYS),
        "default_range": DEFAULT_RANGE_DAYS,
        "max_days": MAX_RANGE_DAYS,
        "today": today.isoformat(),
        **await _filter_choices(session, scope, since),
        "methods": [{"id": key, "label": label} for key, label in METHOD_LABELS.items()],
        "statuses": [{"id": key, "label": label} for key, label in STATUS_LABELS.items()],
    }


async def customer_lookup(session: AsyncSession, staff: dict, raw: str | None) -> dict[str, Any]:
    """Who the customer filter names, for the hint under the field; nobody outside the staff's shop."""
    if not allowed_charts(finance_access(staff)):
        raise PermissionError(NO_ACCESS)
    scope = await chart_scope(session, staff, None)
    text = normalize_customer(raw)
    match = customer_ids(text) if text else None
    if match is None:
        return {"found": False, "valid": text is None}
    clauses = [match, BotUser.is_demo.is_(False)]
    if not scope.owner_view:
        clauses.append(shop_member_clause(scope.shop_id))
    query = select(BotUser.id, BotUser.full_name, BotUser.username).where(*clauses).order_by(BotUser.id).limit(1)
    try:
        user = (await session.execute(query)).first()
    except SQLAlchemyError as exc:
        logger.warning("finance chart customer lookup failed", exc_info=True)
        await rollback_quiet(session)
        raise ChartUnavailableError(CHART_FAILED) from exc
    if user is None:
        return {"found": False, "valid": True}
    user_id, full_name, username = user
    return {"found": True, "valid": True, "id": int(user_id), "name": str(full_name or username or f"#{user_id}")}

