"""Which tools of the «ابزار و پاکسازی» area a signed-in staff member may open, and the area's list page.

The area gathers the cleanup and maintenance pages that sit in different places (the service cleanup page,
the order cleanup tab of the finance settings, the trial reset on the trial users page, the backup settings)
with the owner's health and maintenance pages. Each row is shown only when the route it opens would admit
the staff member, using that route's own scope function, so the list and the sidebar never offer a link that
ends in a refusal and never reveal a tool the route would refuse.

Ported from upstream PGClockBot (MIT); the rows point at ShieldRay's own pages.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.services.authz import authz_from_staff, can_shop
from app.services.order_purge import purge_scope
from app.services.platform_identity import is_explicit_owner_staff
from app.services.service_cleanup import cleanup_scope
from app.services.shop_scope import ShopScopeError, resolve_shop_scope_id

TOOLS_LIST_HREF = "/tools"
TOOLS_TITLE = "ابزار و پاکسازی"
TOOLS_ICON = "solar:tuning-square-2-linear"
SERVICE_CLEANUP_HREF = "/service-cleanup"

SERVICE_CLEANUP = "service_cleanup"
ORDER_CLEANUP = "order_cleanup"
BACKUP = "backup"
HEALTH = "health"
HEALTH_HREF = TOOLS_LIST_HREF + "/health"
RETRIAL = "retrial"
MAINTENANCE = "maintenance"
MAINTENANCE_HREF = TOOLS_LIST_HREF + "/maintenance"
# Pages of the area that light its sidebar entry.
TOOLS_ACTIVE_PREFIXES: tuple[str, ...] = (TOOLS_LIST_HREF, SERVICE_CLEANUP_HREF)


@dataclass(frozen=True, slots=True)
class ToolSection:
    key: str
    label: str
    href: str
    description: str
    icon: str


_SERVICE_CLEANUP = ToolSection(
    SERVICE_CLEANUP, "پاکسازی سرویس‌ها", SERVICE_CLEANUP_HREF,
    "حذف خودکار سرویس‌های منقضی و بی‌حجم", "solar:trash-bin-trash-linear",
)
# The purge tab of the finance settings dialog (the finance page opens it from ``settings=purge``).
_ORDER_CLEANUP = ToolSection(
    ORDER_CLEANUP, "پاکسازی سفارش‌ها", "/finance?tab=orders&settings=purge",
    "حذف سفارش‌ها و پرداخت‌های رهاشده", "solar:cart-large-minimalistic-linear",
)
_HEALTH = ToolSection(
    HEALTH, "سلامت سیستم", HEALTH_HREF,
    "دیتابیس، پنل، ربات، بکاپ و کارهای پس‌زمینه", "solar:pulse-2-linear",
)
_MAINTENANCE = ToolSection(
    MAINTENANCE, "نگهداری سرور", MAINTENANCE_HREF,
    "ربات‌ها، کش، همگام‌سازی، راه‌اندازی مجدد و تعمیر نصب", "solar:settings-minimalistic-linear",
)
# The «تست دوباره» groups live on the trial users page in ShieldRay.
_RETRIAL = ToolSection(
    RETRIAL, "ریست کاربران تست", "/trial-users",
    "تست دوباره برای همه، خریدارها یا کاربران بدون خرید", "solar:test-tube-linear",
)
_BACKUP = ToolSection(
    BACKUP, "بکاپ", "/settings?tab=backup",
    "ساخت، بازگردانی و بکاپ زمان‌بندی‌شده", "solar:download-minimalistic-linear",
)

# (group label, section keys in display order); a group with none of them is left out.
_GROUP_LAYOUT: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("پاکسازی", (SERVICE_CLEANUP, ORDER_CLEANUP)),
    ("کاربران تست", (RETRIAL,)),
    ("نگهداری", (HEALTH, MAINTENANCE, BACKUP)),
)
_BY_KEY = {s.key: s for s in (_SERVICE_CLEANUP, _ORDER_CLEANUP, _RETRIAL, _HEALTH, _MAINTENANCE, _BACKUP)}


def _can_open_service_cleanup(staff: Mapping[str, Any]) -> bool:
    """Same rule as /service-cleanup and its POST routes (``cleanup_scope``)."""
    try:
        cleanup_scope(dict(staff))
    except PermissionError:
        return False
    return True


def _can_open_order_cleanup(staff: Mapping[str, Any]) -> bool:
    """Same rules as the finance page, its settings dialog, and the purge tab inside it (``purge_scope``)."""
    authz = authz_from_staff(dict(staff))
    if not (can_shop(authz, "orders") or can_shop(authz, "payments")):
        return False
    if not (staff.get("role") == "admin" or can_shop(authz, "shop_settings")):
        return False
    try:
        purge_scope(dict(staff))
    except PermissionError:
        return False
    return True


def _can_open_retrial(staff: Mapping[str, Any]) -> bool:
    """The trial users page (``trial_users`` and a shop scope) plus the ``trial_reset`` right its action needs."""
    authz = authz_from_staff(dict(staff))
    if not (can_shop(authz, "trial_users") and can_shop(authz, "trial_reset")):
        return False
    try:
        resolve_shop_scope_id(dict(staff))
    except ShopScopeError:
        return False
    return True


def is_owner_staff(staff: Mapping[str, Any]) -> bool:
    """Same rule as ``require_admin``, which guards the system settings, the health and maintenance pages."""
    return staff.get("role") == "admin" and is_explicit_owner_staff(dict(staff))


def tool_sections(staff: Mapping[str, Any] | None) -> tuple[ToolSection, ...]:
    """Tools the staff member can open, in display order. Empty when unauthenticated."""
    if not staff:
        return ()
    owner = is_owner_staff(staff)
    allowed = {
        SERVICE_CLEANUP: _can_open_service_cleanup(staff),
        ORDER_CLEANUP: _can_open_order_cleanup(staff),
        RETRIAL: _can_open_retrial(staff),
        HEALTH: owner,
        MAINTENANCE: owner,
        BACKUP: owner,
    }
    return tuple(_BY_KEY[key] for _label, keys in _GROUP_LAYOUT for key in keys if allowed[key])


def tool_groups(sections: tuple[ToolSection, ...]) -> list[dict[str, Any]]:
    """The list page of the area: one card per group, one row per allowed tool."""
    keys = {s.key for s in sections}
    groups: list[dict[str, Any]] = []
    for label, members in _GROUP_LAYOUT:
        rows = [
            {"key": key, "label": _BY_KEY[key].label, "href": _BY_KEY[key].href,
             "description": _BY_KEY[key].description, "icon": _BY_KEY[key].icon}
            for key in members
            if key in keys
        ]
        if rows:
            groups.append({"label": label, "rows": rows})
    return groups
