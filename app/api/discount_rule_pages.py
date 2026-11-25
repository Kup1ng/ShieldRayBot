"""Marketing › «تخفیف و کد هدیه» › «تخفیف خودکار»: a shop's automatic discount rules.

The page is the React panel's (``frontend/src/panel/pages/marketing/DiscountRulesPage.tsx``); it
reads ``/api/panel/discount-rules`` and posts the form handlers below. Every handler resolves the
shop from the signed-in staff (``discount_rule_scope``), never from the form.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.customer_features import redirect
from app.api.spa_pages import spa_response
from app.db.models import CouponProgram, DiscountRule
from app.services.discount_rule_admin import (
    MAX_COUNT,
    MAX_DAYS,
    MAX_MONEY,
    MAX_PRIORITY,
    RuleInput,
    delete_rule,
    discount_rule_scope,
    list_rules,
    rule_view,
    save_rule,
    set_rule_enabled,
)
from app.services.coupon_programs import (
    MAX_MONTHLY_CAP,
    MAX_PERCENT as MAX_COUPON_PERCENT,
    MAX_VALID_DAYS,
    TRIGGER_REFERRAL_REWARD,
    TRIGGER_WIN_BACK,
    TRIGGERS,
    ProgramInput,
    load_programs,
    save_program,
)
from app.services.discount_budget import MAX_BUDGET, budget_used, monthly_budget, save_monthly_budget
from app.services.discount_report import REPORT_DAYS, CouponResult, RuleResult, coupon_results, rule_results
from app.services.discount_rules import AUDIENCES, EVENTS, MAX_REDUCTION_BPS
from app.services.gift_codes import gift_code_plan_options
from app.services.marketing_panel import marketing_tabs
from app.services.numbers import parse_int

PAGE = "/discount-rules"
API_PATH = "/api/panel/discount-rules"
NO_ACCESS = "دسترسی ندارید"

AUDIENCE_LABELS = {
    "all": "همهٔ مشتریان",
    "first": "اولین خرید",
    "repeat": "مشتری قبلی",
    "returning": "مشتری برگشتی",
    "early_renewal": "تمدید زودهنگام",
}
EVENT_LABELS = {"new": "خرید سرویس", "renew": "تمدید", "addon": "افزایش حجم یا زمان"}

FormAction = Callable[[int | None, Any], Awaitable[None]]


def authorized_scope(staff: Mapping[str, Any]) -> int | None:
    try:
        return discount_rule_scope(staff)
    except PermissionError:
        raise HTTPException(403, NO_ACCESS) from None


def _int(form: Mapping[str, Any], key: str, *, label: str, upper: int = MAX_MONEY, optional: bool = False) -> int | None:
    raw = str(form.get(key) or "").strip()
    if not raw:
        return None if optional else 0
    try:
        value = parse_int(raw)
    except ValueError:
        raise ValueError(f"«{label}» باید عدد باشد") from None
    if value < 0 or value > upper:
        raise ValueError(f"«{label}» خارج از محدودهٔ مجاز است")
    return value


def _percent_bps(form: Mapping[str, Any]) -> int:
    """Percent typed with up to two decimals («2.5») → basis points."""
    raw = str(form.get("percent") or "").strip().replace("٫", ".")
    if not raw:
        return 0
    try:
        bps = round(float(raw) * 100)
    except ValueError:
        raise ValueError("«درصد» باید عدد باشد") from None
    if not 0 <= bps <= MAX_REDUCTION_BPS:
        raise ValueError(f"«درصد» باید بین ۰ تا {MAX_REDUCTION_BPS // 100} باشد")
    return int(bps)


def _ends_at(form: Mapping[str, Any], *, now: datetime) -> datetime | None:
    days = _int(form, "valid_days", label="مدت اعتبار", upper=MAX_DAYS, optional=True)
    return None if not days else now + timedelta(days=days)


def _plan_ids(form: Any) -> str | None:
    chosen = sorted({str(value).strip() for value in form.getlist("plan_ids") if str(value).strip()})
    return ",".join(chosen) or None


def rule_from_form(form: Any, *, now: datetime) -> RuleInput:
    """The submitted rule; raises ``ValueError`` (safe to show)."""
    mode = "fixed" if form.get("mode") == "fixed" else "percent"
    audience = str(form.get("audience") or "all")
    return RuleInput(
        name=str(form.get("name") or "").strip()[:128],
        audience=audience if audience in AUDIENCES else "",
        min_purchases=int(_int(form, "min_purchases", label="تعداد خرید قبلی", upper=MAX_COUNT) or 0),
        audience_days=int(_int(form, "audience_days", label="تعداد روز", upper=MAX_DAYS) or 0),
        events=",".join(event for event in EVENTS if form.get(f"event_{event}")),
        plan_ids=_plan_ids(form),
        mode=mode,
        percent_bps=_percent_bps(form) if mode == "percent" else 0,
        fixed_amount=int(_int(form, "fixed_amount", label="مبلغ ثابت") or 0) if mode == "fixed" else 0,
        max_per_order=_int(form, "max_per_order", label="سقف هر سفارش", optional=True),
        min_order_amount=int(_int(form, "min_order_amount", label="حداقل خرید") or 0),
        customer_max_count=_int(form, "customer_max_count", label="سقف هر مشتری", upper=MAX_COUNT, optional=True),
        max_uses=_int(form, "max_uses", label="سقف کل استفاده", upper=MAX_COUNT, optional=True),
        ends_at=_ends_at(form, now=now),
        priority=int(_int(form, "priority", label="اولویت", upper=MAX_PRIORITY) or 0),
    )


NO_RULE_RESULT = RuleResult(orders=0, discount=0, sales=0)
NO_COUPON_RESULT = CouponResult(issued=0, used=0)


def rule_row(rule: DiscountRule, *, now: datetime, result: RuleResult = NO_RULE_RESULT) -> dict[str, Any]:
    view = rule_view(rule, now=now)
    return {
        "id": int(rule.id),
        "name": rule.name,
        "enabled": bool(rule.enabled),
        "audience": rule.audience,
        "min_purchases": int(rule.min_purchases or 0),
        "audience_days": int(rule.audience_days or 0),
        "events": [event for event in (rule.events or "").split(",") if event],
        "plan_ids": [int(part) for part in (rule.plan_ids or "").split(",") if part.strip().isdigit()],
        "mode": rule.mode,
        "percent": view.percent,
        "fixed_amount": int(rule.fixed_amount or 0),
        "max_per_order": rule.max_per_order,
        "min_order_amount": int(rule.min_order_amount or 0),
        "customer_max_count": rule.customer_max_count,
        "max_uses": rule.max_uses,
        "used_count": int(rule.used_count or 0),
        "remaining_days": view.remaining_days,
        "is_expired": view.is_expired,
        "priority": int(rule.priority or 0),
        "results": {"orders": result.orders, "discount": result.discount, "sales": result.sales},
    }


def program_from_form(form: Any) -> ProgramInput:
    """The submitted coupon program; raises ``ValueError`` (safe to show)."""
    return ProgramInput(
        enabled=bool(form.get("enabled")),
        percent=int(_int(form, "percent", label="درصد", upper=MAX_COUPON_PERCENT) or 0),
        max_discount=_int(form, "max_discount", label="سقف تخفیف", optional=True) or None,
        min_purchase=int(_int(form, "min_purchase", label="حداقل خرید") or 0),
        valid_days=int(_int(form, "valid_days", label="مدت اعتبار", upper=MAX_VALID_DAYS) or 0),
        monthly_cap=_int(form, "monthly_cap", label="سقف ماهانه", upper=MAX_MONTHLY_CAP, optional=True) or None,
        inactive_days=int(_int(form, "inactive_days", label="روز بدون خرید", upper=MAX_VALID_DAYS) or 0),
    )


# A program the shop never saved shows the model's defaults, switched off; win-back needs a day count
# of at least 1 to save, so it starts at a month.
PROGRAM_DEFAULTS = {
    "percent": 10, "max_discount": None, "min_purchase": 0, "valid_days": 14, "monthly_cap": None, "inactive_days": 0,
}
WIN_BACK_DEFAULT_DAYS = 30


def program_row(trigger: str, program: CouponProgram | None, result: CouponResult = NO_COUPON_RESULT) -> dict[str, Any]:
    defaults = {**PROGRAM_DEFAULTS, "inactive_days": WIN_BACK_DEFAULT_DAYS if trigger == TRIGGER_WIN_BACK else 0}
    values = defaults if program is None else {
        "percent": int(program.percent), "max_discount": program.max_discount,
        "min_purchase": int(program.min_purchase or 0), "valid_days": int(program.valid_days),
        "monthly_cap": program.monthly_cap, "inactive_days": int(program.inactive_days or 0),
    }
    return {
        "trigger": trigger,
        "label": TRIGGERS[trigger],
        "enabled": bool(program is not None and program.enabled),
        "has_monthly_cap": trigger == TRIGGER_REFERRAL_REWARD,
        "has_inactive_days": trigger == TRIGGER_WIN_BACK,
        **values,
        "results": {"issued": result.issued, "used": result.used},
    }


async def page_data(session: AsyncSession, staff: Mapping[str, Any], shop_id: int | None) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    rules = await list_rules(session, shop_id)
    plans = await gift_code_plan_options(session, shop_id=shop_id)
    programs = await load_programs(session, shop_id)
    since = now - timedelta(days=REPORT_DAYS)
    rule_report = await rule_results(session, shop_id, since=since)
    coupon_report = await coupon_results(session, shop_id, since=since)
    return {
        "sections": marketing_tabs(staff),
        "rules": [rule_row(rule, now=now, result=rule_report.get(int(rule.id), NO_RULE_RESULT)) for rule in rules],
        "plans": [{"id": plan_id, "label": name, "is_active": active} for plan_id, name, active in plans],
        "audiences": [{"id": key, "label": AUDIENCE_LABELS[key]} for key in AUDIENCES],
        "events": [{"id": key, "label": EVENT_LABELS[key]} for key in EVENTS],
        "max_percent": MAX_REDUCTION_BPS // 100,
        "programs": [
            program_row(trigger, programs.get(trigger), coupon_report.get(trigger, NO_COUPON_RESULT)) for trigger in TRIGGERS
        ],
        "max_coupon_percent": MAX_COUPON_PERCENT,
        "max_coupon_days": MAX_VALID_DAYS,
        "budget": {"monthly": await monthly_budget(session, shop_id), "used": await budget_used(session, shop_id, at=now)},
        "report_days": REPORT_DAYS,
    }


def register_discount_rule_pages(app: FastAPI, *, require_staff: Callable, get_db: Callable) -> None:
    @app.get(PAGE)
    async def discount_rules_page(staff: dict = Depends(require_staff)) -> Response:
        authorized_scope(staff)
        return spa_response("discount-rules")

    @app.get(API_PATH)
    async def discount_rules_data(
        staff: dict = Depends(require_staff), session: AsyncSession = Depends(get_db),
    ) -> JSONResponse:
        shop_id = authorized_scope(staff)
        return JSONResponse(await page_data(session, staff, shop_id), headers={"Cache-Control": "no-store"})

    async def form_action(request: Request, staff: dict, session: AsyncSession, action: FormAction) -> Response:
        shop_id = authorized_scope(staff)
        form = await request.form()
        try:
            await action(shop_id, form)
        except ValueError as exc:
            await session.rollback()
            return redirect(PAGE, str(exc))
        return redirect(PAGE)

    _register_rule_routes(app, form_action=form_action, require_staff=require_staff, get_db=get_db)


def _register_rule_routes(app: FastAPI, *, form_action: Callable, require_staff: Callable, get_db: Callable) -> None:
    @app.post(f"{PAGE}/rules")
    async def discount_rule_create(
        request: Request, staff: dict = Depends(require_staff), session: AsyncSession = Depends(get_db),
    ) -> Response:
        async def action(shop_id: int | None, form: Any) -> None:
            await save_rule(session, shop_id, rule_from_form(form, now=datetime.now(timezone.utc)))
        return await form_action(request, staff, session, action)

    @app.post(PAGE + "/rules/{rule_id}")
    async def discount_rule_edit(
        rule_id: int, request: Request, staff: dict = Depends(require_staff), session: AsyncSession = Depends(get_db),
    ) -> Response:
        async def action(shop_id: int | None, form: Any) -> None:
            await save_rule(session, shop_id, rule_from_form(form, now=datetime.now(timezone.utc)), rule_id=rule_id)
        return await form_action(request, staff, session, action)

    @app.post(PAGE + "/rules/{rule_id}/toggle")
    async def discount_rule_toggle(
        rule_id: int, request: Request, staff: dict = Depends(require_staff), session: AsyncSession = Depends(get_db),
    ) -> Response:
        async def action(shop_id: int | None, form: Any) -> None:
            await set_rule_enabled(session, shop_id, rule_id, bool(form.get("enabled")))
        return await form_action(request, staff, session, action)

    @app.post(PAGE + "/budget")
    async def discount_budget_save(
        request: Request, staff: dict = Depends(require_staff), session: AsyncSession = Depends(get_db),
    ) -> Response:
        async def action(shop_id: int | None, form: Any) -> None:
            amount = int(_int(form, "monthly_budget", label="بودجهٔ ماهانه", upper=MAX_BUDGET) or 0)
            await save_monthly_budget(session, shop_id, amount)
        return await form_action(request, staff, session, action)

    @app.post(PAGE + "/coupons/{trigger}")
    async def coupon_program_save(
        trigger: str, request: Request, staff: dict = Depends(require_staff), session: AsyncSession = Depends(get_db),
    ) -> Response:
        async def action(shop_id: int | None, form: Any) -> None:
            await save_program(session, shop_id, trigger, program_from_form(form))
        return await form_action(request, staff, session, action)

    @app.post(PAGE + "/rules/{rule_id}/delete")
    async def discount_rule_delete(
        rule_id: int, request: Request, staff: dict = Depends(require_staff), session: AsyncSession = Depends(get_db),
    ) -> Response:
        async def action(shop_id: int | None, form: Any) -> None:
            await delete_rule(session, shop_id, rule_id)
        return await form_action(request, staff, session, action)
