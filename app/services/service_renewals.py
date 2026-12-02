"""Shared renewal arithmetic and customer previews."""

from __future__ import annotations

import math
import secrets
import time
from dataclasses import dataclass, field
from datetime import timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.catalog_pricing import quote_product
from app.services.reseller_catalog import is_sellable_plan
from app.db.models import Order, Plan
from app.services.orders import list_active_plans
from app.services.plan_categories import shop_categories_for_menu
from app.services.renewal_carry import CARRY_TIME, CARRY_VOLUME, plan_carries, plan_carries_remaining_quota
from app.services.formatting import (
    format_bytes, format_expire_short, hold_duration_from_info, is_on_hold_status,
    parse_expire,
)
from app.services.account_hold_guard import assert_service_not_held
from app.services.service_freeze_guard import assert_not_frozen
from app.services.service_live_info import validate_service_info
from app.services.service_scope import service_shop_id

GB = 1024**3
SERVICE_REMOVED_FROM_PANEL = (
    "این سرویس از پنل حذف شده است؛ تمدید یا افزایش آن ممکن نیست. برای بررسی با پشتیبانی تماس بگیرید."
)
PREVIEW_NOTICE = "پیش‌نمایش بر اساس مانده فعلی است؛ مصرف و گذشت زمان تا اجرای تمدید از مانده کم می‌شود."


RENEWAL_CURRENT = "current"
RENEWAL_UPGRADE = "upgrade"
RENEWAL_DOWNGRADE = "downgrade"
RENEWAL_LABELS = {
    RENEWAL_CURRENT: "🔄 پلن فعلی",
    RENEWAL_UPGRADE: "⬆️ ارتقا",
    RENEWAL_DOWNGRADE: "⬇️ تنزل",
}


RENEWAL_TYPE_MISMATCH = "تمدید فقط با پلن‌های همین نوع سرویس ممکن است"
# When nothing of the service's own type can be renewed onto (at most 200 characters: a Telegram alert).
RENEWAL_UNAVAILABLE = (
    "امکان تمدید این سرویس وجود ندارد، چون پلن‌های دستهٔ آن دیگر برای تمدید عرضه نمی‌شوند. "
    "می‌توانید از «خرید اشتراک» یک سرویس جدید تهیه کنید."
)


@dataclass(slots=True)
class RenewalChoices:
    """The plans a service can be renewed onto, as the renewal screen groups them.

    A service with a known plan is renewed only onto plans of the same type (category), so its
    choices are one flat list with the service's own plan first and no categories. A service
    without a known plan keeps the shop-like grouping: its own plan is absent, and the plans are
    reached through their category.
    """

    options: list[Any]
    current: Any | None
    categories: list[Any]
    relations: dict[int, str | None] = field(default_factory=dict)

    @property
    def uncategorized(self) -> list[Any]:
        return [p for p in self.options if getattr(p, "category_id", None) is None]

    def category(self, category_id: int) -> Any | None:
        return next((c for c in self.categories if int(c.id) == int(category_id)), None)

    def in_category(self, category_id: int | None) -> list[Any]:
        if category_id is None:
            return self.uncategorized
        return [p for p in self.options if getattr(p, "category_id", None) is not None
                and int(p.category_id) == int(category_id)]


async def load_service_plan(session: AsyncSession, service: Any) -> Plan | None:
    """The plan the service was sold on, active or not; None when it is unknown.

    A service has no known plan when ``plan_id`` is empty (an imported service) or points at a plan
    that no longer exists. One primary-key read, served from the session when already loaded.
    """
    plan_id = getattr(service, "plan_id", None)
    return None if plan_id is None else await session.get(Plan, int(plan_id))


def is_same_plan_type(service_plan: Any | None, plan: Any) -> bool:
    """Whether ``plan`` is of the service's type: the same category, or both without one.

    A service without a known plan has no type to match, so every plan is accepted for it.
    """
    return service_plan is None or service_plan.category_id == plan.category_id


async def load_renewal_choices(session: AsyncSession, service: Any, *, shop_id: int | None = None) -> RenewalChoices:
    """The renewal choices of ``service`` in its shop's catalog (``shop_id`` None: the bot's own shop)."""
    service_plan = await load_service_plan(session, service)
    plans = await list_active_plans(session, include_trial=False, reseller_id=shop_id)
    # Same-type renewal is one flat list: the shop's categories are only needed to group a service of unknown type.
    categories = [] if service_plan is not None else await shop_categories_for_menu(session, fixed_plans=plans)
    return renewal_choices(plans, categories, service_plan=service_plan)


def renewal_choices(plans: list[Any], categories: list[Any], *, service_plan: Any | None) -> RenewalChoices:
    """The shop's renewable ``plans`` the service may be renewed onto.

    With a known ``service_plan`` only plans of its type are kept and no category grouping is built.
    Without one every plan stays, grouped by the ``categories`` that list them.
    """
    if service_plan is not None:
        plans = [p for p in plans if is_same_plan_type(service_plan, p)]
        categories = []
    current = next((p for p in plans if service_plan is not None and int(p.id) == int(service_plan.id)), None)
    relations = {int(p.id): renewal_relation(current, p) for p in plans}
    ordered = sorted(plans, key=lambda p: relations[int(p.id)] != RENEWAL_CURRENT)
    used = {int(p.category_id) for p in plans if getattr(p, "category_id", None) is not None}
    return RenewalChoices(
        options=ordered,
        current=current,
        categories=[c for c in categories if int(c.id) in used],
        relations=relations,
    )


def _plan_size(plan) -> tuple[float, float]:
    """(volume, days) where an unset or zero value means unlimited."""
    volume = float(plan.data_limit_gb or 0)
    days = float(plan.duration_days or 0)
    return (volume if volume > 0 else math.inf, days if days > 0 else math.inf)


def renewal_relation(current_plan, target_plan) -> str | None:
    """How renewing onto ``target_plan`` compares to the service's plan; None when it is not comparable."""
    if current_plan is None:
        return None
    if int(target_plan.id) == int(current_plan.id):
        return RENEWAL_CURRENT
    current, target = _plan_size(current_plan), _plan_size(target_plan)
    if target == current:
        return None
    if all(t >= c for t, c in zip(target, current, strict=True)):
        return RENEWAL_UPGRADE
    if all(t <= c for t, c in zip(target, current, strict=True)):
        return RENEWAL_DOWNGRADE
    return None


class RenewalPendingReview(ValueError):
    def __init__(self):
        super().__init__("نتیجه تمدید نیاز به بررسی پشتیبانی دارد؛ پرداخت شما ثبت شده است. دوباره خرید نکنید.")


def renewal_terms(plan) -> dict:
    volume = plan.data_limit_gb
    days = plan.duration_days
    if volume is not None and (
        isinstance(volume, bool) or not math.isfinite(float(volume)) or float(volume) < 0
    ):
        raise ValueError("حجم پلن تمدید نامعتبر است")
    if isinstance(days, bool) or days is None or int(days) != days or days < 0:
        raise ValueError("مدت پلن تمدید نامعتبر است")
    volume_bytes = int(float(volume) * GB) if volume else None
    if volume_bytes is not None and volume_bytes <= 0:
        raise ValueError("حجم پلن تمدید نامعتبر است")
    return {
        "version": 1,
        "volume_bytes": volume_bytes,
        "duration_seconds": int(days) * 86400,
        # Frozen on the order so a later plan edit cannot change a paid renewal.
        "carry_volume": plan_carries(plan, CARRY_VOLUME),
        "carry_time": plan_carries(plan, CARRY_TIME),
        # Read by code before the split (a rollback): true only when both parts carry.
        "carry_remaining": plan_carries_remaining_quota(plan),
    }


def terms_carry(terms: dict) -> tuple[bool, bool]:
    """``(volume, time)`` carry of frozen terms; orders paid before the split hold one flag."""
    both = bool(terms.get("carry_remaining", True))
    return bool(terms.get("carry_volume", both)), bool(terms.get("carry_time", both))


def carry_loss_warning(
    *, lost_bytes: int | None, lost_seconds: int | None, volume_after: str, time_after: str
) -> str | None:
    """The buyer-facing warning for a renewal that drops part of the quota: what is lost, what remains.

    None when nothing is left to lose (an unlimited or used-up quota is not "lost").
    """
    lost: list[str] = []
    if lost_bytes:
        lost.append(f"{format_bytes(lost_bytes)} حجم")
    if lost_seconds and lost_seconds >= 60:
        days = f"{lost_seconds / 86400:.1f}".rstrip("0").rstrip(".")
        lost.append(f"{days} روز زمان")
    if not lost:
        return None
    return (
        f"⚠️ توجه: با این تمدید، {' و '.join(lost)} باقی‌ماندهٔ فعلی شما از بین می‌رود و "
        "به دورهٔ جدید منتقل نمی‌شود. "
        f"بعد از تمدید فقط {volume_after} حجم و {time_after} زمان خواهید داشت."
    )


def _renewal_warnings(
    *, on_hold: bool, remaining, added, old_seconds, seconds, new_seconds,
) -> list[str]:
    """The warnings other than a loss: unlimited parts that become limited, and an on-hold start."""
    warnings = []
    if on_hold and new_seconds is None:
        warnings.append("پلن زمان نامحدود، سرویس را بدون انتظار برای اتصال فعال می‌کند.")
    if remaining is None and added is not None:
        warnings.append("با این پلن، حجم نامحدود به حجم محدود پلن تبدیل می‌شود.")
    if old_seconds is None and seconds:
        warnings.append("با این پلن، زمان نامحدود به مدت محدود پلن تبدیل می‌شود.")
    return warnings


def calculate_renewal(info: dict, terms: dict, *, now: int | None = None) -> dict:
    info = validate_service_info(info)
    if info.get("error"):
        raise ValueError("اطلاعات زمان یا حجم سرویس کامل نیست؛ دوباره به‌روزرسانی کنید")
    now = int(time.time()) if now is None else int(now)
    carry_volume, carry_time = terms_carry(terms)
    used = info["used_traffic"]
    old_limit = info["data_limit"]
    remaining = max(0, old_limit - used) if old_limit else None
    added = terms["volume_bytes"]
    transferred = (remaining or 0) if carry_volume and added is not None else 0
    new_remaining = None if added is None else transferred + added
    limit = None if new_remaining is None else used + new_remaining
    old_expire = parse_expire(info.get("expire", info.get("expire_date")))
    if old_expire is not None and old_expire.tzinfo is None:
        old_expire = old_expire.replace(tzinfo=timezone.utc)
    expire_ts = int(old_expire.timestamp()) if old_expire else None
    seconds = terms["duration_seconds"]
    on_hold = is_on_hold_status(info.get("status")) and expire_ts is None
    old_seconds = hold_duration_from_info(info) if on_hold else (
        max(0, expire_ts - now) if expire_ts is not None else None
    )
    carried_seconds = (old_seconds or 0) if carry_time and seconds else 0
    new_seconds = None if seconds == 0 else carried_seconds + seconds
    target_expire = None if new_seconds is None or on_hold else now + new_seconds
    pending_start = on_hold and new_seconds is not None
    payload = {"status": "on_hold" if pending_start else "active", "data_limit": limit or 0, "expire": target_expire or 0}
    if pending_start:
        payload["on_hold_expire_duration"] = new_seconds
    volume_label = lambda value: "نامحدود" if value is None else format_bytes(value)
    time_label = lambda value: "نامحدود" if value is None else f"{value / 86400:.2f}".rstrip("0").rstrip(".") + " روز"
    carry_note = {True: " (منتقل می‌شود)", False: " (از بین می‌رود)"}
    lines = [
        f"حجم مانده: {volume_label(remaining)}{carry_note[carry_volume]}",
        f"حجم پلن: {volume_label(added)}",
        f"حجم پس از تمدید: {volume_label(new_remaining)}",
        f"زمان مانده: {time_label(old_seconds)}{carry_note[carry_time]}",
        f"زمان پلن: {time_label(seconds or None)}",
        f"زمان پس از تمدید: {time_label(new_seconds)}" + (" پس از اتصال" if pending_start else ""),
    ]
    if target_expire:
        lines.append(f"انقضای جدید: {format_expire_short(target_expire)}")
    loss = carry_loss_warning(
        lost_bytes=None if carry_volume else remaining,
        lost_seconds=None if carry_time else old_seconds,
        volume_after=volume_label(new_remaining), time_after=time_label(new_seconds),
    )
    warnings = ([loss] if loss else []) + _renewal_warnings(
        on_hold=on_hold, remaining=remaining, added=added, old_seconds=old_seconds,
        seconds=seconds, new_seconds=new_seconds,
    )
    return {
        "payload": payload, "remaining_bytes": remaining,
        "result_remaining_bytes": new_remaining, "result_seconds": new_seconds,
        # The figures behind `lines`, so a client can write them in its own digits and calendar.
        "remaining_seconds": old_seconds, "result_expire": target_expire, "pending_start": pending_start,
        "carry_remaining": carry_volume and carry_time,
        "carry_volume": carry_volume, "carry_time": carry_time,
        # The loss warning on its own too, so a client writing its own figures can leave this text out.
        "carry_warning": loss,
        # Where the new period starts, for display (service_period); not part of the panel write.
        "period_start": {"used": used, "lifetime": info.get("lifetime_used_traffic")},
        "lines": lines, "warnings": warnings, "notice": PREVIEW_NOTICE,
    }


def assert_service_on_panel(service: Any) -> None:
    """Refuse to sell a renewal or a pack for a service the panel confirmed it no longer has.

    The flag is set only after a clean 404 (see ``service_panel_presence``); taking money for it
    would only end in a paid order that can never be delivered.
    """
    if getattr(service, "panel_missing_at", None) is not None:
        raise ValueError(SERVICE_REMOVED_FROM_PANEL)


async def assert_service_quota_available(session, service_id: int):
    from app.services.service_cancellations import lock_service_mutation
    await lock_service_mutation(session, service_id)
    query = select(Order.id).where(Order.service_id == service_id, Order.service_mutation_pending.is_(True))
    if await session.scalar(query.limit(1)) is not None:
        raise ValueError("تغییر سهمیهٔ قبلی این سرویس هنوز تعیین تکلیف نشده است؛ با پشتیبانی تماس بگیرید")


async def validate_renewal_selection(session, *, user_id, service, plan, shop_id):
    """The frozen renewal terms of ``plan`` for ``service``, or ``ValueError`` when it may not be renewed onto it.

    The plan must be active, non-trial and sold in the shop, and of the service's own type (category).
    A service without a known plan accepts any such plan. Every renewal path validates through here.
    """
    if not plan or not plan.is_active:
        raise ValueError("پلن تمدید نامعتبر است")
    if plan.is_trial:
        raise ValueError("پلن تست برای تمدید مجاز نیست")
    if not await is_sellable_plan(session, shop_id, plan):
        raise ValueError("این پلن در این فروشگاه موجود نیست")
    if service.bot_user_id != user_id:
        raise ValueError("سرویس متعلق به شما نیست")
    if not service.pg_user_id or (service.remark or "").strip() == "linked":
        raise ValueError("تمدید این سرویس از این مسیر ممکن نیست")
    await assert_not_frozen(session, service.id)
    await assert_service_not_held(session, service.id)
    assert_service_on_panel(service)
    if await service_shop_id(session, service) != shop_id:
        raise ValueError("سرویس این فروشگاه نیست")
    if not is_same_plan_type(await load_service_plan(session, service), plan):
        raise ValueError(RENEWAL_TYPE_MISMATCH)
    await assert_service_quota_available(session, service.id)
    return renewal_terms(plan)


async def preview_renewal(session, *, user_id, service, plan) -> dict:
    from app.services.orders import _shop_reseller_id
    from app.services.pasarguard import get_pg

    shop_id = _shop_reseller_id()
    # Checks the service is this buyer's and this shop's before the panel is read.
    terms = await validate_renewal_selection(
        session, user_id=user_id, service=service, plan=plan, shop_id=shop_id,
    )
    pg = get_pg()
    result = calculate_renewal(await pg.get_user_by_id(service.pg_user_id), terms)
    result.pop("payload")
    result.pop("period_start")
    quote = await quote_product(session, plan, shop_id=shop_id)
    return {**result, **quote.payload(), "terms": terms, "plan_name": plan.name, "request_key": secrets.token_hex(16)}
