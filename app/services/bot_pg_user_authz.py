"""Bot PG-user authorization (shared with Web Authz).

Telegram identity (the Owner on the main bot) → AuthzContext → live PG capability
of the main admin → resource scope → action.

Callback/message data may carry a PG user id only. Identity fields are
ignored and treated as tamper → DENY.

Shop bots are isolated from this platform-admin family.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal, Mapping

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import BotUser, UserService
from app.services.authz import AuthDecision, authorize_pg_user_action
from app.services.bot_pg_identity import (
    BotPgIdentity,
    bot_pg_client_for_identity,
    callback_carries_identity_tamper,
    resolve_bot_pg_family_identity,
)
from app.services.pg_user_scope import filter_pg_users_for_staff, is_full_pg_owner, pg_user_in_staff_scope
from app.services import bot_feedback_texts as feedback

BotPgUserAction = Literal[
    "list",
    "search",
    "read",
    "create",
    "update",
    "disable",
    "enable",
    "reset",
    "revoke",
    "delete",
]

_COLLECTION_ACTIONS = frozenset({"list", "search", "create"})
_MUTATE_ID_ACTIONS = frozenset(
    {"update", "disable", "enable", "reset", "revoke", "delete"}
)

# Existing PG user-action keys (role_user_actions / can_pg_user_action).
_PG_USER_ACTION = {
    "create": "create",
    "update": "update",
    "disable": "disable",
    "enable": "enable",
    "reset": "reset_usage",
    "revoke": "revoke_sub",
    "delete": "delete",
}

_DETAIL_RE = re.compile(r"^adm:pg:u:(\d+)$")
_LINK_RE = re.compile(r"^adm:pg:u:(\d+):link$")
_DISABLE_RE = re.compile(r"^adm:pg:dis:(\d+)$")
_ENABLE_RE = re.compile(r"^adm:pg:en:(\d+)$")
_RESET_RE = re.compile(r"^adm:pg:reset:(\d+)$")
_REVOKE_RE = re.compile(r"^adm:pg:rev:(\d+)$")
_EDIT_RE = re.compile(r"^adm:pg:u:(\d+):edit$")
_EDIT_NAME_RE = re.compile(r"^adm:pg:u:(\d+):ed:name$")
_EDIT_GB_RE = re.compile(r"^adm:pg:u:(\d+):ed:gb$")
_EDIT_DAYS_RE = re.compile(r"^adm:pg:u:(\d+):ed:days$")
_EDIT_GRPS_RE = re.compile(r"^adm:pg:u:(\d+):ed:grps$")
_DELASK_RE = re.compile(r"^adm:pg:u:(\d+):delask$")
_DEL_RE = re.compile(r"^adm:pg:u:(\d+):del$")

_ACTION_ID_PATTERNS: dict[str, tuple[re.Pattern[str], ...]] = {
    "read": (_DETAIL_RE, _LINK_RE),
    "disable": (_DISABLE_RE,),
    "enable": (_ENABLE_RE,),
    "reset": (_RESET_RE,),
    "revoke": (_REVOKE_RE,),
    "update": (
        _EDIT_RE,
        _EDIT_NAME_RE,
        _EDIT_GB_RE,
        _EDIT_DAYS_RE,
        _EDIT_GRPS_RE,
    ),
    "delete": (_DELASK_RE, _DEL_RE),
}

_CLIENT_OWNER_KEYS = (
    "admin",
    "owner",
    "owner_username",
    "admin_username",
    "parent_id",
    "web_owner",
)

_USER_MESSAGES = {
    "unauthenticated": feedback.NOT_ADMIN,
    "shop_bot_isolated": feedback.NOT_ADMIN,
    "identity_tamper": feedback.ACTION_NOT_ALLOWED,
    "not_owner": feedback.NOT_ADMIN,
    "pg_permission_denied": feedback.ACTION_NOT_ALLOWED,
    "resource_out_of_scope": feedback.ACTION_NOT_ALLOWED,
    "resource_not_found": feedback.ACTION_NOT_ALLOWED,
    "pg_outage": "به کاربران پاسارگارد دسترسی ندارید",
    "local_safety_denied": feedback.ACTION_NOT_ALLOWED,
    "invalid_resource": feedback.ACTION_NOT_ALLOWED,
}


@dataclass(frozen=True)
class BotPgUserGate:
    allowed: bool
    reason: str
    user_message: str
    resolution: BotPgIdentity | None = None
    staff: dict[str, Any] | None = None
    pg_user: dict[str, Any] | None = None
    pg_client: Any = None
    # A shop's customers are managed by the shop, never from the platform Owner's personal bot:
    # the full Owner's lists hide panel users that a shop's service row holds.
    hide_shop_services: bool = False
    session: AsyncSession | None = None


def _deny(reason: str, *, resolution: BotPgIdentity | None = None) -> BotPgUserGate:
    return BotPgUserGate(
        allowed=False,
        reason=reason,
        user_message=_USER_MESSAGES.get(reason, feedback.ACTION_NOT_ALLOWED),
        resolution=resolution,
    )


def parse_pg_user_callback_id(
    callback_data: str | None, *, kind: BotPgUserAction
) -> int | None:
    """Extract PG user id from a strict callback pattern. Extra fields → None."""
    if not callback_data:
        return None
    raw = str(callback_data).strip()
    patterns = _ACTION_ID_PATTERNS.get(str(kind)) or ()
    for match_re in patterns:
        match = match_re.match(raw)
        if match is None:
            continue
        try:
            uid = int(match.group(1))
        except (TypeError, ValueError):
            return None
        return uid if uid > 0 else None
    return None


def sanitize_pg_user_write_payload(payload: Mapping[str, Any] | None) -> dict[str, Any]:
    """Drop client-supplied owner/scope fields — identity is server-side."""
    if not isinstance(payload, dict):
        return {}
    out = dict(payload)
    for key in _CLIENT_OWNER_KEYS:
        out.pop(key, None)
    return out


async def shop_service_panel_ids(session: AsyncSession, panel_ids: list[int]) -> frozenset[int]:
    """Which of these panel user ids a shop's service row holds (bounded by the ids asked)."""
    wanted = sorted({int(i) for i in panel_ids if isinstance(i, int) and not isinstance(i, bool) and i > 0})
    if not wanted:
        return frozenset()
    rows = await session.scalars(
        select(UserService.pg_user_id).where(
            UserService.pg_user_id.in_(wanted), UserService.shop_id.is_not(None)
        )
    )
    return frozenset(int(i) for i in rows if i is not None)


def _panel_id(user: dict[str, Any]) -> int:
    value = user.get("id")
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


async def _drop_shop_services(gate: "BotPgUserGate", users: list[dict]) -> list[dict]:
    """Remove a shop's services from the Owner's view; with no session, show none (fail closed)."""
    if not gate.hide_shop_services:
        return users
    if gate.session is None:
        return []
    shop_ids = await shop_service_panel_ids(gate.session, [_panel_id(u) for u in users])
    return [u for u in users if _panel_id(u) not in shop_ids]


def _capability_decision(staff: dict[str, Any], action: BotPgUserAction) -> AuthDecision:
    if action in {"list", "search", "read"}:
        # PasarGuard lists, searches and shows users only with ``users.read``.
        return authorize_pg_user_action(staff, "read")
    pg_action = _PG_USER_ACTION.get(str(action))
    if not pg_action:
        return AuthDecision(False, "pg_permission_denied")
    return authorize_pg_user_action(staff, pg_action)


async def _resolve_identity(
    session: AsyncSession | None,
    *,
    db_user: BotUser | None,
    is_reseller_bot: bool,
    callback_data: str | None,
) -> BotPgUserGate | BotPgIdentity:
    if session is None or db_user is None:
        return _deny("unauthenticated")
    got = await resolve_bot_pg_family_identity(
        db_user=db_user,
        is_reseller_bot=is_reseller_bot,
        identity_tamper=callback_carries_identity_tamper(callback_data),
    )
    if isinstance(got, str):
        return _deny(got)
    return got


async def authorize_bot_pg_user_op(
    session: AsyncSession | None,
    *,
    db_user: BotUser | None,
    action: BotPgUserAction,
    callback_data: str | None = None,
    pg_user_id: int | None = None,
    is_reseller_bot: bool = False,
) -> BotPgUserGate:
    """Authorize a PG-user Bot operation (list/search/create or ID-based)."""
    ident = await _resolve_identity(
        session,
        db_user=db_user,
        is_reseller_bot=is_reseller_bot,
        callback_data=callback_data,
    )
    if isinstance(ident, BotPgUserGate):
        return ident
    resolution = ident

    staff = dict(resolution.staff)

    cap = _capability_decision(staff, action)
    if not cap.allowed:
        return BotPgUserGate(
            allowed=False,
            reason=cap.reason or "pg_permission_denied",
            user_message=_USER_MESSAGES.get(
                cap.reason, _USER_MESSAGES["pg_permission_denied"]
            ),
            resolution=resolution,
            staff=staff,
        )

    try:
        pg_client, _as_owner = bot_pg_client_for_identity(resolution)
    except Exception:
        return _deny("pg_outage", resolution=resolution)

    # Only the global Owner needs the filter; scoped principals already see just their own users.
    hide_shop = is_full_pg_owner(staff)
    if action in _COLLECTION_ACTIONS:
        return BotPgUserGate(
            allowed=True,
            reason="ok",
            user_message="",
            resolution=resolution,
            staff=staff,
            pg_client=pg_client,
            hide_shop_services=hide_shop,
            session=session,
        )

    uid = pg_user_id
    if uid is None:
        uid = parse_pg_user_callback_id(callback_data, kind=action)
    try:
        uid_i = int(uid) if uid is not None else 0
    except (TypeError, ValueError):
        uid_i = 0
    if uid_i <= 0:
        return _deny("invalid_resource", resolution=resolution)

    try:
        raw = await pg_client.get_user_by_id(uid_i)
    except Exception:
        return _deny("pg_outage", resolution=resolution)

    if not isinstance(raw, dict):
        return _deny("resource_not_found", resolution=resolution)
    if not pg_user_in_staff_scope(raw, staff) or (
        hide_shop and uid_i in await shop_service_panel_ids(session, [uid_i])
    ):
        return _deny("resource_out_of_scope", resolution=resolution)

    if action in _MUTATE_ID_ACTIONS:
        try:
            from app.services.pg_quota import PgQuotaError, assert_can_mutate_owned_users

            await assert_can_mutate_owned_users(staff, session=session, client=pg_client)
        except PgQuotaError:
            return _deny("local_safety_denied", resolution=resolution)
        except Exception:
            return _deny("pg_outage", resolution=resolution)

    return BotPgUserGate(
        allowed=True,
        reason="ok",
        user_message="",
        resolution=resolution,
        staff=staff,
        pg_user=raw,
        pg_client=pg_client,
        hide_shop_services=hide_shop,
        session=session,
    )


async def list_scoped_pg_users(
    gate: BotPgUserGate,
    *,
    page: int = 0,
    username: str | None = None,
    page_size: int = 10,
) -> tuple[list[dict], int | None]:
    """Fetch a page then clamp to the admin's PG scope (unknown ownership dropped)."""
    if not gate.allowed or gate.pg_client is None or gate.staff is None:
        return [], None
    page = max(0, int(page))
    params: dict[str, Any] = {"offset": page * int(page_size), "limit": int(page_size)}
    q = (username or "").strip()
    if q:
        params["username"] = q
    data = await gate.pg_client.get_users(**params)
    if isinstance(data, list):
        users = [u for u in data if isinstance(u, dict)]
        total = None
    else:
        from app.services.pasarguard import as_list

        users = as_list(data, "users")
        total = None
        if isinstance(data, dict):
            for key in ("total", "count", "total_count"):
                if data.get(key) is not None:
                    try:
                        total = int(data[key])
                        break
                    except (TypeError, ValueError):
                        pass
    scoped = await _drop_shop_services(gate, filter_pg_users_for_staff(users, gate.staff))
    if total is not None and len(scoped) != len(users):
        total = None
    return scoped, total


async def lookup_scoped_pg_user_by_username(
    gate: BotPgUserGate, username: str
) -> dict[str, Any] | None:
    if not gate.allowed or gate.pg_client is None or gate.staff is None:
        return None
    q = (username or "").strip()
    if not q:
        return None
    try:
        raw = await gate.pg_client.get_user_by_username(q)
    except Exception:
        return None
    if not isinstance(raw, dict):
        return None
    if not pg_user_in_staff_scope(raw, gate.staff) or not await _drop_shop_services(gate, [raw]):
        return None
    return raw
