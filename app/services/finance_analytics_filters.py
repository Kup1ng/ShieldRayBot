"""Filters of the finance charts tab: the period, the shop scope and the narrowing choices.

The shop always comes from the signed-in staff member. A shop's staff see their own shop and may
not name another one; only the Owner picks «all shops», the platform shop or one shop. Every other
choice (plan, category, payment method, status group, customer) only narrows rows that are already
inside that scope, so a wrong id or a customer of another shop yields an empty chart, never a leak.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import ColumnElement, and_, func, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import BotUser, Order, Plan, ResellerProfile
from app.services.dashboard_trend import TEHRAN
from app.services.demo_users import non_demo_customer
from app.services.finance_panel import SCOPE_UNKNOWN, FinanceAccess, FinanceScopeError
from app.services.numbers import to_latin_digits
from app.services.shop_scope import is_platform_admin, shop_owner_id

RANGE_DAYS = (7, 30, 90, 180, 365)
DEFAULT_RANGE_DAYS = 30
MAX_RANGE_DAYS = 366
# Ranges longer than this are drawn one bar per week so a chart never has more than ~53 bars.
MAX_DAILY_BUCKETS = 92
WEEK_DAYS = 7
SHOP_ALL = "all"
SHOP_PLATFORM = "platform"
ID_MAX = 2**31 - 1
TELEGRAM_ID_MAX = 2**63 - 1
CUSTOMER_TEXT_MAX = 64

STATUS_GROUPS: dict[str, tuple[str, ...]] = {
    "delivered": ("delivered",),
    "processing": ("paid", "delivering"),
    "waiting": ("pending", "awaiting_receipt", "awaiting_approval"),
    "rejected": ("rejected",),
    "cancelled": ("cancelled",),
}
# Unless a status is picked, money and ranked charts count sales: delivered orders.
SALES_STATUSES = STATUS_GROUPS["delivered"]
OTHER_KEY = "other"
OTHER_LABEL = "سایر"
STATUS_LABELS: dict[str, str] = {
    "delivered": "تحویل‌شده",
    "processing": "پرداخت‌شده، در حال تحویل",
    "waiting": "در انتظار پرداخت",
    "rejected": "ردشده",
    "cancelled": "لغوشده",
}
METHOD_LABELS: dict[str, str] = {
    "card": "کارت به کارت",
    "wallet": "کیف پول",
    "psp": "درگاه آنلاین",
    "bbc": "بزن به کارت",
    "gateway": "درگاه لینک",
    "crypto": "رمزارز",
    "stars": "استارز",
    "staff_free": "رایگان مدیر",
}
# Orders saved without a payment method are grouped under this key.
UNKNOWN_METHOD = "unknown"
UNKNOWN_METHOD_LABEL = "نامشخص"

ChartStatus = Literal["delivered", "processing", "waiting", "rejected", "cancelled"]
ChartMethod = Literal["card", "wallet", "psp", "bbc", "gateway", "crypto", "stars", "staff_free"]

_POSITIVE_ID = r"^[1-9][0-9]{0,9}$"
_ISO_DATE = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
_USERNAME = re.compile(r"^[A-Za-z0-9_]{1,32}$")
_DIGITS = re.compile(r"^[0-9]{1,19}$")

RANGE_INVALID = "بازهٔ زمانی معتبر نیست"
RANGE_TOO_LONG = "بازهٔ زمانی حداکثر ۳۶۶ روز است"
RANGE_FUTURE = "پایان بازه نمی‌تواند بعد از امروز باشد"
SHOP_NOT_FOUND = "فروشگاه پیدا نشد"
SHOP_FILTER_DENIED = "انتخاب فروشگاه فقط برای مدیر اصلی است"


class ChartQuery(BaseModel):
    """Query string of one chart. Every value arrives as text and is checked here, never coerced."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    range: int | None = Field(None, description="one of RANGE_DAYS: that many days ending today")
    start: str | None = Field(None, pattern=_ISO_DATE)
    end: str | None = Field(None, pattern=_ISO_DATE)
    shop: str | None = Field(None, pattern=rf"^({SHOP_ALL}|{SHOP_PLATFORM}|[1-9][0-9]{{0,9}})$")
    plan: str | None = Field(None, pattern=_POSITIVE_ID)
    cat: str | None = Field(None, pattern=_POSITIVE_ID)
    method: ChartMethod | None = None
    status: ChartStatus | None = None
    customer: str | None = Field(None, max_length=CUSTOMER_TEXT_MAX)

    @field_validator("range", mode="before")
    @classmethod
    def _known_range(cls, value: object) -> object:
        if value is None or value == "":
            return None
        # A bool, a float or «nan» never becomes a range; only the listed day counts do.
        if isinstance(value, bool) or not isinstance(value, (int, str)) or str(value) not in {str(days) for days in RANGE_DAYS}:
            raise ValueError(RANGE_INVALID)
        return int(value)

    @field_validator("plan", "cat")
    @classmethod
    def _id_in_column_range(cls, value: str | None) -> str | None:
        if value is not None and int(value) > ID_MAX:
            raise ValueError("شناسه معتبر نیست")
        return value

    @field_validator("shop")
    @classmethod
    def _shop_in_column_range(cls, value: str | None) -> str | None:
        if value and value.isdigit() and int(value) > ID_MAX:
            raise ValueError("شناسه معتبر نیست")
        return value


@dataclass(frozen=True, slots=True)
class ChartWindow:
    """Tehran days ``first_day``..``last_day``; ``start``/``end`` are the UTC instants that bound them."""

    first_day: date
    last_day: date
    step_days: int

    @property
    def start(self) -> datetime:
        return datetime.combine(self.first_day, time.min, TEHRAN)

    @property
    def end(self) -> datetime:
        return datetime.combine(self.last_day + timedelta(days=1), time.min, TEHRAN)

    @property
    def span_days(self) -> int:
        return (self.last_day - self.first_day).days + 1

    @property
    def lead_days(self) -> int:
        """Days missing from the first bar: weeks are counted back from the last day, so the newest bar is whole."""
        return -self.span_days % self.step_days

    @property
    def bucket_count(self) -> int:
        return (self.span_days + self.lead_days) // self.step_days

    def bucket_index(self, day: date) -> int:
        return ((day - self.first_day).days + self.lead_days) // self.step_days

    def buckets(self) -> list[dict[str, str]]:
        """First and last day of every bar, oldest first (ISO dates; the client formats them)."""
        out: list[dict[str, str]] = []
        for index in range(self.bucket_count):
            start = self.first_day + timedelta(days=index * self.step_days - self.lead_days)
            last = start + timedelta(days=self.step_days - 1)
            out.append({"start": max(start, self.first_day).isoformat(), "end": last.isoformat()})
        return out


@dataclass(frozen=True, slots=True)
class ChartScope:
    """Whose rows are counted: every shop, or one shop (``shop_id`` None = the platform shop)."""

    all_shops: bool
    shop_id: int | None
    owner_view: bool

    def column_clause(self, column: ColumnElement[int | None]) -> ColumnElement[bool]:
        if self.all_shops:
            return true()
        return column.is_(None) if self.shop_id is None else column == self.shop_id


@dataclass(frozen=True, slots=True)
class ChartFilters:
    window: ChartWindow
    scope: ChartScope
    plan_id: int | None = None
    category_id: int | None = None
    method: str | None = None
    status: str | None = None
    customer: str | None = None


def tehran_today(now: datetime | None = None) -> date:
    return (now or datetime.now(TEHRAN)).astimezone(TEHRAN).date()


def chart_window(query: ChartQuery, *, now: datetime | None = None) -> ChartWindow:
    """The days a chart covers: a preset ending today, or a custom range of at most a year."""
    today = tehran_today(now)
    if query.start or query.end:
        if not (query.start and query.end):
            raise ValueError(RANGE_INVALID)
        try:
            first, last = date.fromisoformat(query.start), date.fromisoformat(query.end)
        except ValueError:
            raise ValueError(RANGE_INVALID) from None
        if first > last:
            raise ValueError(RANGE_INVALID)
        if last > today:
            raise ValueError(RANGE_FUTURE)
    else:
        days = query.range or DEFAULT_RANGE_DAYS
        first, last = today - timedelta(days=days - 1), today
    span = (last - first).days + 1
    if span > MAX_RANGE_DAYS:
        raise ValueError(RANGE_TOO_LONG)
    return ChartWindow(first_day=first, last_day=last, step_days=1 if span <= MAX_DAILY_BUCKETS else WEEK_DAYS)


async def chart_scope(session: AsyncSession, staff: dict, shop: str | None) -> ChartScope:
    """The shop scope of the signed-in staff member; only the Owner may pick one with ``shop``."""
    if is_platform_admin(staff):
        if not shop or shop == SHOP_ALL:
            return ChartScope(all_shops=True, shop_id=None, owner_view=True)
        if shop == SHOP_PLATFORM:
            return ChartScope(all_shops=False, shop_id=None, owner_view=True)
        shop_id = int(shop)
        found = await session.scalar(select(ResellerProfile.user_id).where(ResellerProfile.user_id == shop_id).limit(1))
        if found is None:
            raise ValueError(SHOP_NOT_FOUND)
        return ChartScope(all_shops=False, shop_id=shop_id, owner_view=True)
    if shop:
        raise PermissionError(SHOP_FILTER_DENIED)
    own = shop_owner_id(staff)
    if not own:
        raise FinanceScopeError(SCOPE_UNKNOWN)
    return ChartScope(all_shops=False, shop_id=int(own), owner_view=False)


async def resolve_filters(session: AsyncSession, staff: dict, query: ChartQuery, *, now: datetime | None = None) -> ChartFilters:
    window = chart_window(query, now=now)
    scope = await chart_scope(session, staff, query.shop)
    return ChartFilters(
        window=window,
        scope=scope,
        plan_id=int(query.plan) if query.plan else None,
        category_id=int(query.cat) if query.cat else None,
        method=query.method,
        status=query.status,
        customer=normalize_customer(query.customer),
    )


def normalize_customer(raw: str | None) -> str | None:
    """A Telegram id (digits in any script) or a username without «@»; anything else matches nobody."""
    text = to_latin_digits(raw or "").strip().lstrip("@")
    return text or None


def customer_ids(customer: str) -> ColumnElement[bool] | None:
    """``bot_users`` rows the customer text names, or None when the text cannot name anyone."""
    if _DIGITS.fullmatch(customer) and int(customer) <= TELEGRAM_ID_MAX:
        return BotUser.telegram_id == int(customer)
    if _USERNAME.fullmatch(customer):
        return func.lower(BotUser.username) == customer.lower()
    return None


def customer_clause(column: ColumnElement[int], customer: str | None) -> ColumnElement[bool]:
    if customer is None:
        return true()
    match = customer_ids(customer)
    if match is None:
        return column.in_([])
    return column.in_(select(BotUser.id).where(match))


def plan_clause(column: ColumnElement[int | None], filters: ChartFilters) -> ColumnElement[bool]:
    clauses: list[ColumnElement[bool]] = []
    if filters.plan_id is not None:
        clauses.append(column == filters.plan_id)
    if filters.category_id is not None:
        clauses.append(column.in_(select(Plan.id).where(Plan.category_id == filters.category_id)))
    return and_(true(), *clauses)


def order_status_clause(status: str | None, *, default: tuple[str, ...] | None) -> ColumnElement[bool]:
    statuses = STATUS_GROUPS[status] if status else default
    return true() if statuses is None else Order.status.in_(statuses)


def order_clauses(filters: ChartFilters, *, default_statuses: tuple[str, ...] | None) -> list[ColumnElement[bool]]:
    """Orders inside the window and the scope that match every filter; demo customers are left out."""
    window = filters.window
    clauses: list[ColumnElement[bool]] = [
        Order.created_at >= window.start,
        Order.created_at < window.end,
        filters.scope.column_clause(Order.reseller_id),
        non_demo_customer(Order.user_id),
        plan_clause(Order.plan_id, filters),
        order_status_clause(filters.status, default=default_statuses),
        customer_clause(Order.user_id, filters.customer),
    ]
    if filters.method is not None:
        clauses.append(Order.payment_method == filters.method)
    return clauses


def method_label(method: str | None) -> str:
    if not method or method == UNKNOWN_METHOD:
        return UNKNOWN_METHOD_LABEL
    return METHOD_LABELS.get(method, method)


def allowed_charts(access: FinanceAccess) -> frozenset[str]:
    """Charts the staff member may load: payment data needs «payments», the shop comparison is the Owner's."""
    charts = {"summary", "status", "kind", "methods", "average", "plans", "categories", "customers", "refunds"}
    if access.can_payments:
        charts |= {"cashflow", "payments"}
    if access.platform:
        charts.add("shops")
    return frozenset(charts) if access.any_list else frozenset()
