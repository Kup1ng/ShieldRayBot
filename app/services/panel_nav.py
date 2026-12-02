"""Web panel navigation registry: one list of sections and items for the sidebar and Mini App.

Each item carries the same visibility rule as the route it opens, so the menu never offers a
link that ends in «دسترسی مجاز نیست». Labels follow the panel glossary (docs/NAV_SETTINGS.md).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from app.services.settings_tab_groups import (
    BOT_AREA,
    CUSTOMER_AREA,
    CUSTOMER_AREA_ICON,
    CUSTOMER_AREA_TITLE,
    CUSTOMER_LIST_TAB,
    settings_area_of,
)
from app.services.users import PANEL_SETTINGS_KEYS

TOOLS_KEY = "tools"
TOOLS_TITLE = "ابزار و پاکسازی"
TOOLS_LIST_HREF = "/tools"
# The area's list and the pages it gathers that have no sidebar entry of their own light it.
TOOLS_ACTIVE_PREFIXES: tuple[str, ...] = (TOOLS_LIST_HREF, "/service-cleanup")

SYSTEM = "system"
SHOP = "shop"
PG = "pg"

DOT_INBOX = "inbox_alert"
DOT_TICKETS = "tickets_unread"
DOT_CANCEL = "cancel_alert"

MARKETING_KEY = "marketing"
# The marketing entry opens the list of the marketing area (app/api/marketing_pages.py).
MARKETING_LIST_HREF = "/marketing"
BROADCAST_KEY = "broadcast"
# Group messages have their own entry in «فروشگاه»: the platform page for the owner, the shop page for a shop.
# Visibility comes from marketing_nav, which mirrors each route's guard, so the hrefs below are the only two.
BROADCAST_HREFS: tuple[str, ...] = ("/broadcast", "/shop-broadcast")
# Campaigns were merged into group messages: their page lights the group-message entry, not «بازاریابی».
CAMPAIGNS_HREF = "/campaigns"


@dataclass(frozen=True, slots=True)
class NavViewer:
    """What the sidebar needs to know about the signed-in staff member."""

    role: str
    perms: frozenset[str]
    is_owner: bool
    marketing_hrefs: tuple[str, ...] = ()
    # (label, href) of each tool of «ابزار و پاکسازی» the viewer may open; its entry and the search read it.
    tool_links: tuple[tuple[str, str], ...] = ()

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_reseller(self) -> bool:
        return self.role == "reseller"

    @property
    def has_bot(self) -> bool:
        return self.is_admin or bool(self.perms) or self.is_reseller



def viewer_from_context(
    staff: Mapping[str, Any] | None,
    *,
    is_owner: bool,
    marketing_sections: Iterable[Any] = (),
    tool_sections: Iterable[Any] = (),
) -> NavViewer:
    staff = staff or {}
    return NavViewer(
        role=str(staff.get("role") or ""),
        perms=frozenset(str(p) for p in (staff.get("permissions") or [])),
        is_owner=bool(is_owner),
        marketing_hrefs=tuple(str(s.href) for s in marketing_sections),
        tool_links=tuple((str(s.label), str(s.href)) for s in tool_sections),
    )


@dataclass(frozen=True, slots=True)
class NavLocation:
    path: str
    tab: str

    def is_panel_settings(self) -> bool:
        # ``system`` is the list of the system settings area (settings_hub.SYSTEM_LIST_TAB).
        return self.path.startswith("/settings") and (self.tab in PANEL_SETTINGS_KEYS or self.tab == "system")


@dataclass(frozen=True, slots=True)
class NavItem:
    key: str
    label: str
    href: str
    icon: str
    active: bool = False
    dot: str = ""


@dataclass(frozen=True, slots=True)
class NavSection:
    key: str
    label: str
    tone: str
    items: tuple[NavItem, ...]


Rule = Callable[[NavViewer], bool]
ActiveRule = Callable[[NavLocation], bool]


@dataclass(frozen=True, slots=True)
class _ItemSpec:
    key: str
    label: str
    href: str
    icon: str
    visible: Rule
    active: ActiveRule
    dot: str = ""


def _starts(*prefixes: str) -> ActiveRule:
    return lambda loc: any(loc.path.startswith(p) for p in prefixes)


def _exact(path: str) -> ActiveRule:
    return lambda loc: loc.path == path


def _perm(*keys: str) -> Rule:
    return lambda v: v.is_admin or any(k in v.perms for k in keys)


def _owner(v: NavViewer) -> bool:
    return v.is_owner


def _is_bot_settings_page(loc: NavLocation) -> bool:
    if loc.path.startswith(("/shop-settings", "/message-variables")):
        return True
    return loc.path.startswith("/settings") and not loc.is_panel_settings()


def _bot_settings_active(loc: NavLocation) -> bool:
    return _is_bot_settings_page(loc) and settings_area_of(loc.tab) == BOT_AREA


def _customer_settings_active(loc: NavLocation) -> bool:
    return _is_bot_settings_page(loc) and settings_area_of(loc.tab) == CUSTOMER_AREA


def _shop_settings_rule(v: NavViewer) -> bool:
    return not v.is_owner and "shop_settings" in v.perms


_DASHBOARD = _ItemSpec("home", "داشبورد", "/home", "home", lambda v: True, _exact("/home"))
_INBOX = _ItemSpec("inbox", "مرکز اقدام", "/inbox", "inbox", lambda v: True, _starts("/inbox"), DOT_INBOX)

_SYSTEM_OWNER: tuple[_ItemSpec, ...] = (
    _DASHBOARD,
    _INBOX,
    _ItemSpec("system_settings", "تنظیمات سیستم", "/settings?tab=system", "gear", _owner,
              lambda loc: loc.is_panel_settings() or loc.path.startswith("/security")),
)

_SYSTEM_STAFF: tuple[_ItemSpec, ...] = (
    _DASHBOARD,
    _INBOX,
    _ItemSpec("account", "حساب و امنیت", "/security", "sliders", lambda v: True, _starts("/security")),
)

_SHOP_ITEMS: tuple[_ItemSpec, ...] = (
    _ItemSpec("shop_overview", "نمای کلی فروشگاه", "/dashboard", "shield-check", _perm("dashboard"), _exact("/dashboard")),
    # A shop owner's own platform wallet belongs with the shop, not with the account section.
    _ItemSpec("my_subscription", "کیف پول من", "/my-subscription/wallet", "card",
              lambda v: v.is_reseller and not v.is_owner, _starts("/my-subscription")),
    # A shop sets what its customers pay for the Owner's plans.
    _ItemSpec("my_prices", "قیمت‌های من", "/my-prices", "tag",
              lambda v: v.is_reseller and not v.is_owner and "my_prices" in v.perms, _starts("/my-prices")),
    _ItemSpec("users", "کاربران ربات", "/users", "users", _owner, _starts("/users")),
    _ItemSpec("customers", "مشتریان", "/users", "users",
              lambda v: not v.is_owner and "dashboard" in v.perms, _starts("/users")),
    _ItemSpec("resellers", "نمایندگان", "/resellers", "resellers", _owner, _starts("/resellers")),
    _ItemSpec("finance", "مالی", "/finance", "cart", _perm("orders", "payments"),
              _starts("/finance", "/orders", "/payments", "/service-cancellations"), DOT_CANCEL),
    # Only the Owner manages plans; a shop sells them at its own prices.
    _ItemSpec("plans", "پلن‌ها", "/plans", "plans", _owner, _starts("/plans")),
    _ItemSpec("tickets", "پشتیبانی", "/tickets", "ticket",
              lambda v: v.is_owner or "tickets" in v.perms, _starts("/tickets"), DOT_TICKETS),
    # Placeholders: href and visibility come from marketing_nav (see _broadcast_item and _marketing_item).
    _ItemSpec(BROADCAST_KEY, "پیام گروهی", "", "broadcast", lambda v: False, lambda loc: False),
    _ItemSpec(MARKETING_KEY, "بازاریابی", "", "megaphone", lambda v: False, lambda loc: False),
    # One entry for the «ابزار و پاکسازی» area, when the viewer may open at least one of its tools.
    _ItemSpec(TOOLS_KEY, TOOLS_TITLE, TOOLS_LIST_HREF, "tools", lambda v: bool(v.tool_links),
              _starts(*TOOLS_ACTIVE_PREFIXES)),
    _ItemSpec("staff_actions", "گزارش کارکنان", "/staff-actions", "receipt",
              lambda v: v.is_owner or v.is_reseller, _starts("/staff-actions")),
    _ItemSpec("customer_settings", CUSTOMER_AREA_TITLE, f"/settings?tab={CUSTOMER_LIST_TAB}", CUSTOMER_AREA_ICON,
              _owner, _customer_settings_active),
    _ItemSpec("shop_customer_settings", CUSTOMER_AREA_TITLE, f"/shop-settings?tab={CUSTOMER_LIST_TAB}",
              CUSTOMER_AREA_ICON, _shop_settings_rule, _customer_settings_active),
    _ItemSpec("bot_settings", "تنظیمات ربات", "/settings", "bot", _owner, _bot_settings_active),
    _ItemSpec("shop_settings", "تنظیمات فروشگاه", "/shop-settings", "bot", _shop_settings_rule, _bot_settings_active),
)

_PG_ITEMS: tuple[_ItemSpec, ...] = (
    _ItemSpec("connection_test", "تست اتصال سرویس", "/connection-status", "pulse", _owner, _starts("/connection-status")),
)

def _items(specs: Iterable[_ItemSpec], viewer: NavViewer, loc: NavLocation) -> list[NavItem]:
    items: list[NavItem] = []
    for spec in specs:
        if spec.key in _DYNAMIC_ITEMS:
            item = _DYNAMIC_ITEMS[spec.key](spec, viewer, loc)
            if item is not None:
                items.append(item)
        elif spec.visible(viewer):
            items.append(NavItem(spec.key, spec.label, spec.href, spec.icon, bool(spec.active(loc)), spec.dot))
    return items


def _broadcast_item(spec: _ItemSpec, viewer: NavViewer, loc: NavLocation) -> NavItem | None:
    """The group-message page the viewer may open (platform or shop), as its own entry."""
    href = next((h for h in BROADCAST_HREFS if h in viewer.marketing_hrefs), None)
    if href is None:
        return None
    return NavItem(spec.key, spec.label, href, spec.icon, loc.path.startswith((href, CAMPAIGNS_HREF)))


def _marketing_item(spec: _ItemSpec, viewer: NavViewer, loc: NavLocation) -> NavItem | None:
    """One entry for every other marketing section the viewer may open; it opens the list of those sections."""
    # Campaigns open from the group-message page when the viewer has one; otherwise they stay in this list.
    has_group_page = any(href in viewer.marketing_hrefs for href in BROADCAST_HREFS)
    nested = (*BROADCAST_HREFS, CAMPAIGNS_HREF) if has_group_page else BROADCAST_HREFS
    hrefs = [href for href in viewer.marketing_hrefs if href not in nested]
    if not hrefs:
        return None
    paths = (MARKETING_LIST_HREF, *(href.split("?")[0] for href in hrefs))
    active = any(loc.path.startswith(path) for path in paths)
    return NavItem(spec.key, spec.label, MARKETING_LIST_HREF, spec.icon, active)


_DYNAMIC_ITEMS: dict[str, Callable[[_ItemSpec, NavViewer, NavLocation], NavItem | None]] = {
    BROADCAST_KEY: _broadcast_item,
    MARKETING_KEY: _marketing_item,
}


def build_sidebar(viewer: NavViewer, *, path: str, tab: str = "") -> tuple[NavSection, ...]:
    """Sidebar sections for ``viewer`` at ``path`` (``tab`` is the ``?tab=`` value, if any)."""
    loc = NavLocation(path=path or "/", tab=tab or "")
    system_specs = _SYSTEM_OWNER if viewer.is_owner else _SYSTEM_STAFF
    sections = [NavSection(SYSTEM, "سیستم" if viewer.is_owner else "حساب", "home",
                           tuple(_items(system_specs, viewer, loc)))]
    if viewer.has_bot:
        sections.append(NavSection(SHOP, "فروشگاه", "bot", tuple(_items(_SHOP_ITEMS, viewer, loc))))
    pg_items = tuple(_items(_PG_ITEMS, viewer, loc))
    if pg_items:
        sections.append(NavSection(PG, "پاسارگارد", "pg", pg_items))
    return tuple(sections)


_ALL_SPECS: dict[str, _ItemSpec] = {
    s.key: s for s in (*_SYSTEM_OWNER, *_SYSTEM_STAFF, *_SHOP_ITEMS, *_PG_ITEMS) if s.key not in _DYNAMIC_ITEMS
}

# Mini App «پنل وب» shortcuts in display order: (id the Mini App script knows, registry key).
MINIAPP_OWNER_SHORTCUTS: tuple[tuple[str, str], ...] = (
    ("resellers", "resellers"),
    ("finance", "finance"),
    ("users", "users"),
    ("tickets", "tickets"),
    ("dashboard", "shop_overview"),
)
MINIAPP_RESELLER_SHORTCUTS: tuple[tuple[str, str], ...] = (
    ("home", "home"),
    ("finance", "finance"),
    ("tickets", "tickets"),
    ("shop", "shop_settings"),
)


def miniapp_shortcuts(pairs: Iterable[tuple[str, str]]) -> list[dict[str, str]]:
    """Shortcut links with the sidebar's own labels and paths."""
    return [{"id": link_id, "label": _ALL_SPECS[key].label, "path": _ALL_SPECS[key].href} for link_id, key in pairs]
