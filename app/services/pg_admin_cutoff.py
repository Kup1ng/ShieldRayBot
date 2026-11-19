"""Cut and restore a reseller's PasarGuard admin: enable or disable it and list the users it owns.

Used when a reseller package expires (and when a renewal restores it). Both helpers are
best-effort panel calls; the caller records which users it disabled so a restore only
re-enables those.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

DISABLED_STATUS = "disabled"
USERS_PAGE_SIZE = 200
# Stop paging after this many users so a misbehaving panel cannot loop forever.
MAX_USERS_SCANNED = 50_000


def _page_users(data: Any) -> list[Any]:
    if isinstance(data, dict):
        users = data.get("users") or data.get("items") or []
    else:
        users = data
    return users if isinstance(users, list) else []


def _enabled_user_ids(users: list[Any]) -> list[int]:
    ids: list[int] = []
    for user in users:
        if not isinstance(user, dict):
            continue
        if str(user.get("status") or "").strip().lower() == DISABLED_STATUS:
            continue
        try:
            ids.append(int(user.get("id")))
        except (TypeError, ValueError):
            continue
    return ids


async def list_owned_user_ids(pg: Any, admin_username: str) -> list[int]:
    """Ids of the panel users this admin owns that are not disabled yet.

    Users already disabled are left out, so an expiry records only the users it cut itself
    and its restore never re-enables one disabled for another reason (a cancelled, refunded
    or voided service).
    """
    uname = (admin_username or "").strip()
    ids: list[int] = []
    if not uname:
        return ids
    offset = 0
    while offset <= MAX_USERS_SCANNED:
        try:
            data = await pg.get_users(admin=uname, limit=USERS_PAGE_SIZE, offset=offset)
        except Exception:  # noqa: BLE001 - any panel failure ends the scan; the caller keeps what it has
            logger.exception("list users of admin failed admin=%s", uname)
            break
        users = _page_users(data)
        ids.extend(_enabled_user_ids(users))
        if len(users) < USERS_PAGE_SIZE:
            break
        offset += USERS_PAGE_SIZE
    return ids


async def set_admin_enabled(pg: Any, username: str, *, enabled: bool) -> None:
    """Best-effort enable or disable of a PasarGuard admin across API field variants."""
    uname = (username or "").strip()
    if not uname:
        return
    # PasarGuard's admin update has only ``status``; unknown keys are accepted and ignored, so
    # ``status`` must come first or the admin is never actually disabled or enabled.
    payloads: list[dict[str, Any]] = (
        [{"status": "active"}, {"enabled": True}, {"is_disabled": False}]
        if enabled
        else [{"status": "disabled"}, {"enabled": False}, {"is_disabled": True}]
    )
    last_err: Exception | None = None
    for payload in payloads:
        try:
            await pg.modify_admin(uname, payload)
            return
        except Exception as exc:  # noqa: BLE001 - try the next payload variant
            last_err = exc
    if last_err:
        logger.warning("set admin enabled=%s failed admin=%s: %s", enabled, uname, last_err)
