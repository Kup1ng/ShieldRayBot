"""Charts of the finance tab: orders, sales, cash and refunds over time, and the top plans, categories,
customers and shops, for one shop scope and a set of filters.

Every chart is one or two aggregate queries (GROUP BY in PostgreSQL) over a window of at most 366
Tehran days, and ranked lists are cut with LIMIT. Unless a status is picked, money and ranked charts
count sales (delivered orders) and only the status chart counts every order. Money is integer toman.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import Date, Select, case, cast, func, literal, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.db.models import Order, Payment, ServiceCancellation, UserService
from app.services.dashboard_trend import TEHRAN
from app.services.db_safe import rollback_quiet
from app.services.demo_users import non_demo_customer
from app.services.finance_analytics_filters import (
    OTHER_KEY,
    OTHER_LABEL,
    SALES_STATUSES,
    STATUS_GROUPS,
    STATUS_LABELS,
    UNKNOWN_METHOD,
    ChartFilters,
    ChartQuery,
    ChartWindow,
    allowed_charts,
    customer_clause,
    method_label,
    order_clauses,
    plan_clause,
    resolve_filters,
)
from app.services.finance_analytics_rankings import categories_chart, customers_chart, plans_chart, shops_chart
from app.services.finance_panel import FinanceAccess, finance_access

logger = logging.getLogger(__name__)

# Four payment methods and «سایر», one chart colour each.
METHOD_SERIES_LIMIT = 5
METHOD_ROW_LIMIT = 12
# Orders paid from the customer's purse or taken free by staff bring no new money in.
NON_CASH_METHODS = ("wallet", "staff_free")
KIND_LABELS = {"purchase": "خرید جدید", "renewal": "تمدید", "addon": "بستهٔ حجم و زمان"}
CHART_FAILED = "بارگذاری این نمودار انجام نشد؛ دوباره تلاش کنید."
NO_ACCESS = "دسترسی ندارید"
# Filters a chart cannot apply, so the screen can say so instead of silently ignoring them.
IGNORED_FILTERS: dict[str, tuple[str, ...]] = {
    "cashflow": ("cat", "plan", "status"),
    "refunds": ("method", "status"),
    "payments": ("status",),
    "shops": ("shop",),
}

ChartBuilder = Callable[[AsyncSession, ChartFilters, FinanceAccess], Awaitable[dict[str, Any]]]


class UnknownChartError(LookupError):
    """No chart has this name."""


class ChartUnavailableError(RuntimeError):
    """The chart's query failed; the message is safe to show."""


# ---- shared pieces --------------------------------------------------------------------------


def _bucket(column: ColumnElement[datetime], window: ChartWindow) -> ColumnElement[int]:
    """Index of the bar a timestamp falls in (``ChartWindow.bucket_index`` of its Tehran day)."""
    local_day = cast(func.timezone(TEHRAN.key, column), Date)
    return (local_day - literal(window.first_day, Date) + window.lead_days) // window.step_days


def _sales_statuses(filters: ChartFilters) -> tuple[str, ...]:
    return STATUS_GROUPS[filters.status] if filters.status else SALES_STATUSES


def _grouped(keys: Sequence[ColumnElement[Any]], inner: Select[Any], amount: ColumnElement[Any] | None = None) -> Select[Any]:
    """Count (and sum ``amount``) per key over ``inner``'s rows: ``(*keys, count, sum)``.

    The keys are computed in a subquery and grouped by its columns: an expression with bound
    parameters repeated in GROUP BY would get new parameters, which PostgreSQL cannot match.
    """
    summed = amount if amount is not None else literal(0)
    source = inner.add_columns(*(key.label(f"k{i}") for i, key in enumerate(keys)), summed.label("amount")).subquery()
    columns = [source.c[f"k{i}"] for i in range(len(keys))]
    return select(*columns, func.count(), func.coalesce(func.sum(source.c.amount), 0)).group_by(*columns)


def _series(window: ChartWindow, *, unit: str, groups: Sequence[tuple[str, str]], values: dict[str, list[int]]) -> dict[str, Any]:
    series = [{"key": key, "label": label, "values": values[key], "total": sum(values[key])} for key, label in groups]
    total = sum(item["total"] for item in series)
    return {
        "type": "series",
        "unit": unit,
        "step_days": window.step_days,
        "buckets": window.buckets(),
        "series": series,
        "total": total,
        "has_data": total > 0,
    }


def _empty_values(keys: Sequence[str], window: ChartWindow) -> dict[str, list[int]]:
    return {key: [0] * window.bucket_count for key in keys}


def _add_at(values: list[int], bucket: object, amount: object) -> None:
    index = int(bucket or 0)
    if 0 <= index < len(values):
        values[index] += int(amount or 0)


def _add(values: dict[str, list[int]], key: str, bucket: object, amount: object) -> None:
    if key in values:
        _add_at(values[key], bucket, amount)


def _sales_orders(filters: ChartFilters) -> Select[Any]:
    return select().select_from(Order).where(*order_clauses(filters, default_statuses=SALES_STATUSES))


# ---- over time --------------------------------------------------------------------------------


async def status_chart(session: AsyncSession, filters: ChartFilters, _access: FinanceAccess) -> dict[str, Any]:
    """Orders per bar, stacked by status group (every status unless one is picked)."""
    window = filters.window
    inner = select().select_from(Order).where(*order_clauses(filters, default_statuses=None))
    rows = (await session.execute(_grouped([_bucket(Order.created_at, window), Order.status], inner))).all()
    group_of = {status: group for group, statuses in STATUS_GROUPS.items() for status in statuses}
    values = _empty_values(list(STATUS_GROUPS), window)
    for bucket, status, count, _amount in rows:
        _add(values, group_of.get(str(status), ""), bucket, count)
    groups = [(key, STATUS_LABELS[key]) for key in STATUS_GROUPS if filters.status in (None, key)]
    return _series(window, unit="count", groups=groups, values=values)


def _order_kind() -> ColumnElement[str]:
    return case(
        (Order.note.like("renew:%"), "renewal"),
        (Order.note.like("svc_addon:%"), "addon"),
        else_="purchase",
    )


async def kind_chart(session: AsyncSession, filters: ChartFilters, _access: FinanceAccess) -> dict[str, Any]:
    """Sales per bar, stacked by new purchase, renewal and add-on pack."""
    window = filters.window
    rows = (await session.execute(_grouped([_bucket(Order.created_at, window), _order_kind()], _sales_orders(filters)))).all()
    values = _empty_values(list(KIND_LABELS), window)
    for bucket, kind, count, _amount in rows:
        _add(values, str(kind), bucket, count)
    return _series(window, unit="count", groups=list(KIND_LABELS.items()), values=values)


async def methods_chart(session: AsyncSession, filters: ChartFilters, _access: FinanceAccess) -> dict[str, Any]:
    """Sales amount per bar, stacked by payment method; the smallest methods share «سایر»."""
    window = filters.window
    method = func.coalesce(Order.payment_method, UNKNOWN_METHOD)
    rows = (await session.execute(_grouped([_bucket(Order.created_at, window), method], _sales_orders(filters), Order.amount))).all()
    totals: dict[str, int] = {}
    for _bucket_index, key, _count, amount in rows:
        totals[str(key)] = totals.get(str(key), 0) + int(amount or 0)
    ranked = sorted((key for key, total in totals.items() if total > 0), key=lambda key: (-totals[key], key))
    head = ranked if len(ranked) <= METHOD_SERIES_LIMIT else ranked[: METHOD_SERIES_LIMIT - 1]
    shown = set(head)
    values = _empty_values([*head, OTHER_KEY], window)
    for bucket, key, _count, amount in rows:
        _add(values, str(key) if str(key) in shown else OTHER_KEY, bucket, amount)
    groups = [(key, method_label(key)) for key in head]
    if len(head) < len(ranked):
        groups.append((OTHER_KEY, OTHER_LABEL))
    return _series(window, unit="amount", groups=groups, values=values)


async def average_chart(session: AsyncSession, filters: ChartFilters, _access: FinanceAccess) -> dict[str, Any]:
    """Average sale per bar; ``total`` is the average over the whole range."""
    window = filters.window
    rows = (await session.execute(_grouped([_bucket(Order.created_at, window)], _sales_orders(filters), Order.amount))).all()
    counts, amounts = [0] * window.bucket_count, [0] * window.bucket_count
    for bucket, count, amount in rows:
        _add_at(counts, bucket, count)
        _add_at(amounts, bucket, amount)
    averages = [amount // count if count else 0 for count, amount in zip(counts, amounts, strict=True)]
    payload = _series(window, unit="amount", groups=[("average", "میانگین هر فروش")], values={"average": averages})
    orders = sum(counts)
    payload.update(total=sum(amounts) // orders if orders else 0, counts=counts, has_data=orders > 0)
    return payload


def _topup_rows(filters: ChartFilters) -> Select[Any]:
    """Approved wallet top-ups of the window in the scope (their purse's shop)."""
    window = filters.window
    clauses = [
        Payment.is_wallet_topup.is_(True),
        Payment.status == "approved",
        Payment.created_at >= window.start,
        Payment.created_at < window.end,
        filters.scope.column_clause(Payment.wallet_shop_id),
        non_demo_customer(Payment.user_id),
        customer_clause(Payment.user_id, filters.customer),
    ]
    if filters.method is not None:
        clauses.append(Payment.method == filters.method)
    return select().select_from(Payment).where(*clauses)


async def cashflow_chart(session: AsyncSession, filters: ChartFilters, _access: FinanceAccess) -> dict[str, Any]:
    """Money in per bar: sales paid directly (not from the purse) and approved wallet top-ups."""
    window = filters.window
    direct = ChartFilters(window=window, scope=filters.scope, method=filters.method, customer=filters.customer)
    orders = _sales_orders(direct).where(func.coalesce(Order.payment_method, "").not_in(NON_CASH_METHODS))
    values = _empty_values(["orders", "topups"], window)
    for bucket, _count, amount in (await session.execute(_grouped([_bucket(Order.created_at, window)], orders, Order.amount))).all():
        _add(values, "orders", bucket, amount)
    topups = _grouped([_bucket(Payment.created_at, window)], _topup_rows(filters), Payment.amount)
    for bucket, _count, amount in (await session.execute(topups)).all():
        _add(values, "topups", bucket, amount)
    groups = [("orders", "پرداخت مستقیم سفارش"), ("topups", "شارژ کیف پول")]
    return _series(window, unit="amount", groups=groups, values=values)


_APPROVED_CANCELLATION = ServiceCancellation.status == "approved"
_REFUND = case((_APPROVED_CANCELLATION, func.coalesce(ServiceCancellation.refund_amount, 0)), else_=0)


def _cancellation_rows(filters: ChartFilters) -> Select[Any]:
    """Cancellation requests of the window in the scope; the plan filters go through the service."""
    window = filters.window
    return (
        select()
        .select_from(ServiceCancellation)
        .outerjoin(UserService, UserService.id == ServiceCancellation.service_id)
        .where(
            ServiceCancellation.created_at >= window.start,
            ServiceCancellation.created_at < window.end,
            filters.scope.column_clause(ServiceCancellation.reseller_id),
            non_demo_customer(ServiceCancellation.user_id),
            customer_clause(ServiceCancellation.user_id, filters.customer),
            plan_clause(UserService.plan_id, filters),
        )
    )


async def refunds_chart(session: AsyncSession, filters: ChartFilters, _access: FinanceAccess) -> dict[str, Any]:
    """Cancellation requests and approved cancellations per bar, with the money returned to purses."""
    window = filters.window
    keys = [_bucket(ServiceCancellation.created_at, window), case((_APPROVED_CANCELLATION, "approved"), else_="open")]
    values = _empty_values(["requests", "approved"], window)
    money = [0] * window.bucket_count
    for bucket, state, count, amount in (await session.execute(_grouped(keys, _cancellation_rows(filters), _REFUND))).all():
        _add(values, "requests", bucket, count)
        if state == "approved":
            _add(values, "approved", bucket, count)
            _add_at(money, bucket, amount)
    payload = _series(window, unit="count", groups=[("requests", "درخواست لغو"), ("approved", "لغو تأییدشده")], values=values)
    payload["refunds"] = {"label": "مبلغ برگشتی به کیف پول", "values": money, "total": sum(money)}
    return payload


# ---- one-number and funnel charts --------------------------------------------------------------


async def _topup_total(session: AsyncSession, filters: ChartFilters) -> int:
    query = _topup_rows(filters).add_columns(func.coalesce(func.sum(Payment.amount), 0))
    return int((await session.execute(query)).scalar() or 0)


async def _refund_total(session: AsyncSession, filters: ChartFilters) -> int:
    query = _cancellation_rows(filters).add_columns(func.coalesce(func.sum(_REFUND), 0))
    return int((await session.execute(query)).scalar() or 0)


async def summary_chart(session: AsyncSession, filters: ChartFilters, access: FinanceAccess) -> dict[str, Any]:
    """Headline figures: orders, delivered, sales, average sale, conversion, refunds and top-ups."""
    sale = Order.status.in_(_sales_statuses(filters))
    delivered = func.coalesce(func.sum(case((Order.status == "delivered", 1), else_=0)), 0)
    sales_count = func.coalesce(func.sum(case((sale, 1), else_=0)), 0)
    sales_amount = func.coalesce(func.sum(case((sale, Order.amount), else_=0)), 0)
    row = (
        await session.execute(
            select(func.count(), delivered, sales_count, sales_amount).select_from(Order).where(*order_clauses(filters, default_statuses=None))
        )
    ).one()
    orders, delivered_count, sold, amount = (int(value or 0) for value in row)
    return {
        "type": "summary",
        "orders": orders,
        "delivered": delivered_count,
        "sales": amount,
        "sales_count": sold,
        "average": amount // sold if sold else 0,
        "conversion_pct": round(delivered_count * 100 / orders) if orders else None,
        "refunds": await _refund_total(session, filters),
        "topups": await _topup_total(session, filters) if access.can_payments else None,
        "has_data": orders > 0,
    }


async def payments_chart(session: AsyncSession, filters: ChartFilters, _access: FinanceAccess) -> dict[str, Any]:
    """Payments started for the period's orders against the approved ones, per payment method."""
    any_status = ChartFilters(
        window=filters.window, scope=filters.scope, plan_id=filters.plan_id, category_id=filters.category_id, customer=filters.customer
    )
    clauses = [*order_clauses(any_status, default_statuses=None), Payment.is_wallet_topup.is_(False)]
    if filters.method is not None:
        clauses.append(Payment.method == filters.method)
    approved = func.coalesce(func.sum(case((Payment.status == "approved", 1), else_=0)), 0)
    rows = (
        await session.execute(
            select(Payment.method, func.count(), approved)
            .select_from(Payment)
            .join(Order, Order.id == Payment.order_id)
            .where(*clauses)
            .group_by(Payment.method)
            .order_by(func.count().desc())
            .limit(METHOD_ROW_LIMIT)
        )
    ).all()
    items = [
        {"key": str(method), "label": method_label(method), "started": int(started), "approved": int(done), "rate_pct": round(int(done) * 100 / int(started)) if started else None}
        for method, started, done in rows
    ]
    started, done = sum(i["started"] for i in items), sum(i["approved"] for i in items)
    return {
        "type": "funnel",
        "rows": items,
        "started": started,
        "approved": done,
        "rate_pct": round(done * 100 / started) if started else None,
        "has_data": started > 0,
    }


CHART_BUILDERS: dict[str, ChartBuilder] = {
    "summary": summary_chart,
    "status": status_chart,
    "kind": kind_chart,
    "methods": methods_chart,
    "average": average_chart,
    "cashflow": cashflow_chart,
    "plans": plans_chart,
    "categories": categories_chart,
    "customers": customers_chart,
    "shops": shops_chart,
    "refunds": refunds_chart,
    "payments": payments_chart,
}


async def chart_payload(session: AsyncSession, staff: dict, chart: str, query: ChartQuery, *, now: datetime | None = None) -> dict[str, Any]:
    """One chart for the signed-in staff member, in their own shop scope.

    Raises ``UnknownChartError`` for a name that is not a chart, ``PermissionError`` (or
    ``FinanceScopeError``) when the staff member may not see it, ``ValueError`` for a bad filter,
    and ``ChartUnavailableError`` when the database query fails.
    """
    builder = CHART_BUILDERS.get(chart)
    if builder is None:
        raise UnknownChartError(chart)
    access = finance_access(staff)
    if chart not in allowed_charts(access):
        raise PermissionError(NO_ACCESS)
    try:
        filters = await resolve_filters(session, staff, query, now=now)
        body = await builder(session, filters, access)
    except SQLAlchemyError as exc:
        logger.warning("finance chart %s failed", chart, exc_info=True)
        await rollback_quiet(session)
        raise ChartUnavailableError(CHART_FAILED) from exc
    return {"chart": chart, "ignored": list(IGNORED_FILTERS.get(chart, ())), **body}
