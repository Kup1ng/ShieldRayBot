"""Describes bot-settings forms (tabs, groups, fields) as JSON for the React panel.

The forms still post the existing settings handlers with ``s_<key>`` fields; this module only turns the
``SETTING_GROUPS`` catalogue and the saved values into plain data. Secret values are never included, only
whether one is saved.
"""

from __future__ import annotations

import re
from typing import Any

from app.services.resource_cost import heavy_setting_note
from app.services.settings_button_labels import PLATFORM_ONLY_BTN_KEYS
from app.services.settings_tab_groups import SettingsTab, SettingsTabGroup, settings_area, settings_area_of
from app.services.screen_titles import SCREEN_TEXT_TAB, platform_only_screen_text_keys
from app.services.customer_notice_texts import (
    CLEANUP_GROUP as NOTICE_CLEANUP_GROUP,
    STAFF_ACTION_GROUP as NOTICE_STAFF_ACTION_GROUP,
)
from app.services.users import (
    PLATFORM_ONLY_SETTING_GROUPS,
    SECRET_KEYS,
    SETTING_GROUPS,
    SETTING_VISIBILITY,
    TAB_SETTING_GROUPS,
    normalize_force_join_channel_value,
)

TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
FORCE_JOIN_GROUP = "کانال اجباری"
TERMS_GROUP = "قوانین ورود به ربات"
USER_ALERT_GROUP = "هشدار سرویس کاربر"
SHOP_NOTIFICATION_GROUPS = frozenset({USER_ALERT_GROUP, NOTICE_STAFF_ACTION_GROUP, NOTICE_CLEANUP_GROUP})
USER_ALERT_CAPTION = "هشدار خودکار برای مشتری‌های فروشگاه شما وقتی حجم یا زمان سرویس رو به اتمام است."
IMPORT_ADMINS_GROUP = "مسیرها و ادمین‌های مجاز"
# A group's own warning, drawn inside its box under the title.
GROUP_NOTICES = {FORCE_JOIN_GROUP: "forcejoin", TERMS_GROUP: "terms"}
MONEY_NUMBER_KEYS = frozenset({"referral_bonus", "stars_toman_per_star"})
MONEY_LIST_KEYS = frozenset({"wallet_topup_presets"})
LIST_PLACEHOLDERS = {"wallet_topup_presets": "50000", "service_import_paths": "/sub", "service_import_admins": "admin"}
_MEDIA_PATH = re.compile(r"^[\w.\-]+(?:/[\w.\-]+)*$")


def media_url(stored: str) -> str:
    """The panel URL of an uploaded file, or "" for anything that is not a plain relative path."""
    path = (stored or "").strip()
    if not path or ".." in path or not _MEDIA_PATH.fullmatch(path):
        return ""
    return f"/media/{path}"


def threshold_unit(field: tuple, values: dict[str, str]) -> dict[str, Any]:
    """A «threshold» field's unit: the setting that holds it, its saved value (or the first) and the choices."""
    unit_key, choices = field[4]
    allowed = [value for value, _label in choices]
    saved = str(values.get(unit_key, "") or "")
    return {
        "key": unit_key,
        "value": saved if saved in allowed else allowed[0],
        "options": [{"value": value, "label": label} for value, label in choices],
    }


def field_payload(field: tuple, values: dict[str, str]) -> dict[str, Any]:
    """One settings field: its kind, saved value and the rule that hides it."""
    key, label = field[0], field[1]
    kind = field[2] if len(field) > 2 else "text"
    help_text = field[3] if len(field) > 3 else ""
    options = field[4] if len(field) > 4 else []
    raw = str(values.get(key, "") or "")
    payload: dict[str, Any] = {"key": key, "label": label, "kind": kind, "help": help_text, "options": [], "value": raw}
    if kind == "toggle":
        payload["value"] = raw in TRUE_VALUES
        payload["heavy"] = heavy_setting_note(key) or None
    elif kind == "password" or key in SECRET_KEYS:
        payload["value"] = ""
        payload["has_value"] = bool(raw)
    elif kind == "select":
        payload["options"] = [{"value": value, "label": text} for value, text in options]
        payload["value"] = raw or (options[0][0] if options else "")
    elif kind == "image":
        payload["preview_url"] = media_url(raw)
    elif kind == "force_channels":
        # Saved as JSON, but older installs may hold one channel per line.
        payload["value"] = normalize_force_join_channel_value(raw)
    elif kind == "list":
        payload["list_kind"] = "money" if key in MONEY_LIST_KEYS else "text"
        payload["placeholder"] = LIST_PLACEHOLDERS.get(key, "")
    elif kind == "number":
        payload["money"] = key in MONEY_NUMBER_KEYS
    elif kind == "threshold":
        payload["unit"] = threshold_unit(field, values)
    rule = SETTING_VISIBILITY.get(key)
    payload["show_when"] = {"key": rule[0], "values": list(rule[1])} if rule else None
    return payload


def visible_groups(tab: str) -> dict[str, list[tuple]]:
    """The groups a shop sees on one tab: platform-only groups, buttons, screens and paths are removed."""
    groups = {
        name: SETTING_GROUPS[name]
        for name in TAB_SETTING_GROUPS.get(tab, [])
        if name in SETTING_GROUPS and name not in PLATFORM_ONLY_SETTING_GROUPS
    }
    if tab == "service_import":
        groups.pop(IMPORT_ADMINS_GROUP, None)
    if tab == "buttons":
        groups = {name: kept for name, fields in groups.items() if (kept := [f for f in fields if f[0] not in PLATFORM_ONLY_BTN_KEYS])}
    if tab == SCREEN_TEXT_TAB:
        hidden = platform_only_screen_text_keys()
        groups = {name: kept for name, fields in groups.items() if (kept := [f for f in fields if f[0] not in hidden])}
    if tab == "notifications":
        # Ops keys are Owner-only: a shop's notifications are its customers' alerts and notice texts.
        groups = {name: fields for name, fields in groups.items() if name in SHOP_NOTIFICATION_GROUPS}
    return groups


def sections_payload(groups: dict[str, list[tuple]], values: dict[str, str], *, caption: str = "") -> list[dict[str, Any]]:
    return [
        {
            "title": name,
            "notice": GROUP_NOTICES.get(name),
            "caption": caption,
            "fields": [field_payload(field, values) for field in fields],
        }
        for name, fields in groups.items()
    ]


def listed_tabs(group: SettingsTabGroup) -> tuple[SettingsTab, ...]:
    """The tabs the React pages list: a merged tab is listed as its sections, each its own ``?tab=``."""
    return tuple(section for tab in group.tabs for section in (tab.sections or (tab,)))


def area_payload(tab: str, *, base: str, bot_title: str) -> dict[str, str]:
    """The settings area ``tab`` belongs to: the page title and the address of the area's first page."""
    area = settings_area(settings_area_of(tab), base=base, bot_title=bot_title)
    return {"key": area.key, "title": area.title, "href": area.list_href}


def nav_payload(groups: tuple[SettingsTabGroup, ...], base: str) -> list[dict[str, Any]]:
    """The grouped tab strip; a tab with its own page links there instead of ``?tab=``."""
    return [
        {
            "key": group.key,
            "label": group.label,
            "active": group.is_active,
            "tabs": [{"key": tab.key, "label": tab.label, "href": tab.href or f"{base}?tab={tab.key}"} for tab in listed_tabs(group)],
        }
        for group in groups
    ]
