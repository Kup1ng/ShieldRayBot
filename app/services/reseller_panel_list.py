"""Data of the reseller list, its create forms, risk-tag picker and the application queue for the React panel.

The functions repeat what the server-rendered ``/resellers`` and ``/resellers/applications`` pages
showed: only the platform owner manages shops, and nothing here returns a password, API key,
token or hash.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import BotUser, ResellerApplication, ResellerProfile
from app.services.account_hold_actions import HoldRow, may_hold_shops, shop_hold_rows
from app.services.account_hold_payload import row_hold_fields
from app.services.color_tags import (
    color_tag_meta,
    color_tags_for_ui,
    effective_color_tag,
    normalize_color_filter,
    normalize_color_tag,
)
from app.services.list_query import (
    DEFAULT_LIST_PAGE_SIZE,
    build_list_pager,
    filter_by_search,
    list_offset,
    normalize_search_q,
    parse_list_page,
)
from app.services.resellers import (
    FEATURE_PERMS,
    get_reseller_panel_base_url,
    list_applications,
)
from app.services.setup_wizard import default_panel_base_url
from app.services.user_search import clean_handle
from app.services.users import get_setting

# Shops read before the search and risk-tag filters; a platform with more shops than this narrows by search.
LIST_SCAN_LIMIT = 2000
SETTING_ON = frozenset({"1", "true", "yes", "on"})
# What each application status lets the reviewer do.
APPLICATION_OPS = {"awaiting_approval": ["approve", "reject"]}


@dataclass(frozen=True, slots=True)
class ListQuery:
    color: str | None
    q: str
    page: int

    @classmethod
    def parse(cls, color: str | None, q: str | None, page: str | None) -> ListQuery:
        return cls(color=normalize_color_filter(color), q=normalize_search_q(q), page=parse_list_page(page))


def _tag(user: BotUser) -> dict[str, str]:
    meta = color_tag_meta(effective_color_tag(user))
    return {"key": meta.key, "title": meta.title_fa}


def _status_of(profile: ResellerProfile) -> str:
    return "active" if profile.is_active else "inactive"


def _setup_of(profile: ResellerProfile) -> str:
    if profile.setup_completed_at:
        return "complete"
    return "no_bot" if profile.web_username else "none"


async def _scan_rows(session: AsyncSession) -> list[tuple[BotUser, ResellerProfile]]:
    query = (
        select(BotUser, ResellerProfile)
        .join(ResellerProfile, ResellerProfile.user_id == BotUser.id)
        .order_by(ResellerProfile.id.desc())
        .limit(LIST_SCAN_LIMIT)
    )
    return [(user, profile) for user, profile in (await session.execute(query)).all()]


def _filter_rows(rows: list[tuple[BotUser, ResellerProfile]], query: ListQuery) -> list[tuple[BotUser, ResellerProfile]]:
    if query.color:
        rows = [pair for pair in rows if effective_color_tag(pair[0]) == query.color]
    if not query.q:
        return rows
    return filter_by_search(
        rows,
        clean_handle(query.q),
        lambda pair: (
            pair[0].id,
            pair[0].telegram_id,
            pair[0].username,
            pair[0].full_name,
            pair[0].role,
            pair[1].web_username,
            pair[1].bot_username,
        ),
    )


def _row(user: BotUser, profile: ResellerProfile, hold: HoldRow | None, *, may_hold: bool) -> dict[str, Any]:
    return {
        "user_id": int(user.id),
        "name": user.full_name or user.username or "",
        "telegram_id": user.telegram_id,
        "role": user.role,
        "tag": _tag(user),
        "status": _status_of(profile),
        "bot_username": profile.bot_username,
        "web_username": profile.web_username,
        "setup": _setup_of(profile),
        # The warning before deleting a user with money on the wallet.
        "wallet_balance": int(user.wallet_balance or 0),
        **row_hold_fields(hold, may_hold=may_hold),
    }


async def list_payload(session: AsyncSession, query: ListQuery, *, staff: dict[str, Any]) -> dict[str, Any]:
    """One page of shops, with the filters echoed back and the open account holds of the page."""
    rows = _filter_rows(await _scan_rows(session), query)
    size = DEFAULT_LIST_PAGE_SIZE
    pager = build_list_pager(page=query.page, page_size=size, fetched=len(rows), total=len(rows))
    visible = rows[list_offset(pager["page"], size) :][:size]
    may_hold = may_hold_shops(staff)
    holds = await shop_hold_rows(session, staff, [int(user.id) for user, _profile in visible])
    return {
        "q": query.q,
        "color": query.color or "",
        "color_tags": _picker_tags(),
        "can": {"account_hold": may_hold},
        "rows": [_row(user, profile, holds.get(int(user.id)), may_hold=may_hold) for user, profile in visible],
        "pager": pager,
    }


def _picker_tags() -> list[dict[str, str]]:
    return [{"key": tag["key"], "title": tag["title_fa"]} for tag in color_tags_for_ui()]


def create_options_payload() -> dict[str, Any]:
    """What the create form needs: the owner's permission switches and risk tags."""
    return {
        "feature_perms": [{"key": key, "label": label} for key, label in FEATURE_PERMS],
        "color_tags": _picker_tags(),
    }


async def panel_settings_payload(session: AsyncSession) -> dict[str, Any]:
    """The address sent in approval messages, with what is in use now and the default."""
    custom_url = (await get_setting(session, "reseller_panel_base_url") or "").strip()
    show_apply = await get_setting(session, "show_reseller_apply", "1")
    return {
        "panel_url": await get_reseller_panel_base_url(session),
        "custom_panel_url": custom_url,
        "default_panel_url": default_panel_base_url(),
        "show_reseller_apply": str(show_apply or "").strip().lower() in SETTING_ON,
    }


async def color_tag_payload(user: BotUser) -> dict[str, Any]:
    """The picker of one shop owner's risk tag."""
    return {
        "user_id": int(user.id),
        "name": user.full_name or user.username or "",
        "color_tag": normalize_color_tag(user.color_tag),
        "tags": _picker_tags(),
    }


def _application_row(application: ResellerApplication) -> dict[str, Any]:
    user = application.user
    return {
        "id": int(application.id),
        # The applicant's name opens their user card in place (the owner reviews applications).
        "user_id": int(user.id) if user else None,
        "user_name": (user.full_name or user.username or "") if user else "",
        "telegram_id": user.telegram_id if user else None,
        "note": application.note or "",
        "status": application.status,
        "ops": APPLICATION_OPS.get(application.status, []),
    }


async def applications_payload(session: AsyncSession) -> dict[str, Any]:
    """The newest applications."""
    return {"rows": [_application_row(application) for application in await list_applications(session)]}
