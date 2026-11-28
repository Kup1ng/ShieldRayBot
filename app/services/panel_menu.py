"""The web panel's navigation for one signed-in staff member.

The sidebar gating in one place, so the React panel shows exactly the sections and items this
staff member may open. Presentation only: every page and
action still checks permissions on the server; hiding an item here never grants or denies access.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from app.services.resellers import RESELLER_SETTINGS_TABS
from app.services.service_cleanup import cleanup_scope
from app.services.settings_tab_groups import (
    BOT_AREA,
    CUSTOMER_AREA,
    CUSTOMER_AREA_TITLE,
    CUSTOMER_LIST_TAB,
    area_tab_keys,
)
from app.services.users import SETTINGS_TABS

# Paths the panel settings tabs live under (the "web panel" settings, not the bot settings).
PANEL_SETTINGS_TABS = ("general", "backup", "pwa", "ssl", "update")

# The PasarGuard section keeps one entry: the owner's panel connection settings.
PG_CONNECTION_HREF = "/settings?tab=bot"
# Group messages are their own entry: the platform page for the Owner, the shop page for a shop. Which one
# a person may open comes from marketing_nav, which mirrors each route's guard.
BROADCAST_HREFS: tuple[str, ...] = ("/broadcast", "/shop-broadcast")
# Campaigns open from the group-message page, so that entry stays lit on them.
CAMPAIGNS_HREF = "/campaigns"


@dataclass(slots=True)
class NavItem:
    id: str
    href: str
    label: str
    icon: str
    # Paths (prefixes) that keep this item highlighted, e.g. /orders for «مدیریت مالی».
    match: list[str] = field(default_factory=list)
    # Sidebar dot: "inbox", "tickets" or "cancellations" — the client reads the live counts.
    dot: str | None = None
    # ``?tab=`` values that light this item on its own address ("" = no tab); empty means any tab.
    tabs: list[str] = field(default_factory=list)


@dataclass(slots=True)
class NavSection:
    id: str
    label: str
    items: list[NavItem]


def _perm_list(staff: Mapping[str, Any], key: str) -> list[str]:
    raw = staff.get(key) or []
    return [str(p) for p in raw] if isinstance(raw, (list, tuple, set)) else []


def _can_open_service_cleanup(staff: Mapping[str, Any]) -> bool:
    """Same rule as the cleanup page and its posts (``cleanup_scope``)."""
    try:
        cleanup_scope(dict(staff))
    except PermissionError:
        return False
    return True


def _system_section(*, is_owner: bool) -> NavSection:
    settings = (
        NavItem("panel-settings", "/settings?tab=general", "تنظیمات وب پنل", "solar:settings-linear", ["/security"])
        if is_owner
        else NavItem("panel-settings", "/security", "تنظیمات وب پنل", "solar:settings-linear", ["/security"])
    )
    items = [
        NavItem("home", "/home", "داشبورد", "solar:home-2-linear"),
        NavItem("inbox", "/inbox", "اعلان‌ها", "solar:bell-linear", ["/inbox"], dot="inbox"),
        settings,
    ]
    return NavSection("system", "وب پنل", items)


def _marketing_items(marketing: Sequence[Any]) -> list[NavItem]:
    """«پیام گروهی» on its own (with campaigns), then one «بازاریابی و وفاداری» entry for every other page."""
    hrefs = [str(getattr(s, "href", None) or s["href"]) for s in marketing]
    items: list[NavItem] = []
    broadcast = next((href for href in BROADCAST_HREFS if href in hrefs), None)
    if broadcast:
        match = [broadcast, CAMPAIGNS_HREF] if CAMPAIGNS_HREF in hrefs else [broadcast]
        items.append(NavItem("broadcast", broadcast, "پیام گروهی", "solar:plain-linear", match))
    # Without a group-message page (campaigns permission only), campaigns stay under marketing.
    others = [href for href in hrefs if href not in BROADCAST_HREFS and not (broadcast and href == CAMPAIGNS_HREF)]
    if others:
        prefixes = [href.split("?")[0] for href in others]
        items.append(NavItem("marketing", others[0], "بازاریابی و وفاداری", "solar:gift-linear", prefixes))
    return items


def _shop_section(
    staff: Mapping[str, Any],
    *,
    is_owner: bool,
    marketing: Sequence[Any],
) -> NavSection:
    perms = _perm_list(staff, "permissions")
    role = str(staff.get("role") or "")
    is_admin = role == "admin"
    is_reseller = role == "reseller"
    items: list[NavItem] = []
    if is_admin or "dashboard" in perms:
        items.append(NavItem("dashboard", "/dashboard", "نمای کلی", "solar:chart-2-linear"))
    if is_reseller and not is_owner:
        items.append(NavItem("my-subscription", "/my-subscription/wallet", "کیف پول من", "solar:wallet-linear", ["/my-subscription"]))
    if is_reseller and not is_owner and "my_prices" in perms:
        items.append(NavItem("my-prices", "/my-prices", "قیمت‌های من", "solar:tag-price-linear", ["/my-prices"]))
    if is_owner:
        items.append(NavItem("users", "/users", "کاربران", "solar:users-group-rounded-linear", ["/users"]))
    elif "dashboard" in perms:
        items.append(NavItem("users", "/users", "مشتریان", "solar:users-group-rounded-linear", ["/users"]))
    if is_owner:
        items.append(NavItem("resellers", "/resellers", "نمایندگان", "solar:user-hand-up-linear", ["/resellers"]))
    if is_admin or "orders" in perms or "payments" in perms:
        items.append(
            NavItem(
                "finance", "/finance", "مدیریت مالی", "solar:wallet-money-linear",
                ["/finance", "/orders", "/payments", "/service-cancellations"], dot="cancellations",
            )
        )
    if is_owner:
        items.append(NavItem("plans", "/plans", "پلن‌ها", "solar:box-linear", ["/plans"]))
    if is_owner or "tickets" in perms:
        items.append(NavItem("tickets", "/tickets", "پشتیبانی", "solar:chat-round-dots-linear", ["/tickets"], dot="tickets"))
    items.extend(_marketing_items(marketing))
    if _can_open_service_cleanup(staff):
        items.append(NavItem("service-cleanup", "/service-cleanup", "پاکسازی سرویس‌ها", "solar:trash-bin-trash-linear", ["/service-cleanup"]))
    if is_owner or is_reseller:
        items.append(NavItem("staff-actions", "/staff-actions", "گزارش کارکنان", "solar:document-text-linear", ["/staff-actions"]))
    if is_owner or "shop_settings" in perms:
        items.extend(_settings_items(is_owner=is_owner))
    if is_owner:
        items.append(NavItem("connection-status", "/connection-status", "وضعیت اتصال", "solar:pulse-2-linear", ["/connection-status"]))
    return NavSection("shop", "پنل ربات", items)


# The Owner edits the bot connection as a bot settings tab in the React panel (settings_panel.OWNER_BOT_TAB).
OWNER_BOT_TAB_KEY = "bot"


def _settings_items(*, is_owner: bool) -> list[NavItem]:
    """«مشتری و سرویس», then the bot settings: two areas of one settings page, each lit on its own tabs."""
    base, tabs = ("/settings", [*SETTINGS_TABS, (OWNER_BOT_TAB_KEY, "")]) if is_owner else ("/shop-settings", RESELLER_SETTINGS_TABS)
    return [
        NavItem(
            "customer-settings", f"{base}?tab={CUSTOMER_LIST_TAB}", CUSTOMER_AREA_TITLE,
            "solar:users-group-two-rounded-linear", tabs=area_tab_keys(tabs, CUSTOMER_AREA),
        ),
        NavItem(
            "settings", base, "تنظیمات", "solar:tuning-2-linear", ["/message-variables"],
            tabs=area_tab_keys(tabs, BOT_AREA),
        ),
    ]


def _pg_section() -> NavSection:
    return NavSection("pg", "پنل پاسارگارد", [NavItem("pg-connection", PG_CONNECTION_HREF, "اتصال پنل", "solar:plug-circle-linear")])


def panel_nav(
    staff: Mapping[str, Any],
    *,
    is_owner: bool,
    marketing: Sequence[Any] = (),
) -> list[dict[str, Any]]:
    """Sections and items for the sidebar, in display order; empty sections are dropped."""
    role = str(staff.get("role") or "")
    perms = _perm_list(staff, "permissions")
    has_bot = role == "admin" or bool(perms) or role == "reseller"
    sections = [_system_section(is_owner=is_owner)]
    if has_bot:
        sections.append(_shop_section(staff, is_owner=is_owner, marketing=marketing))
    if is_owner:
        sections.append(_pg_section())
    return [asdict(section) for section in sections if section.items]
