"""Bot authorization for read-only PasarGuard pages (inbounds, admins).

Same chain as the node/host/catalog gates: Telegram identity (the Owner) -> PG page capability ->
the main admin's client. A shop bot and tampered callback data fail closed.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import BotUser
from app.services import bot_feedback_texts as feedback
from app.services.authz import authorize_pg_page
from app.services.bot_pg_identity import (
    bot_pg_client_for_identity,
    callback_carries_identity_tamper,
    resolve_bot_pg_family_identity,
)
from app.services.platform_identity import is_explicit_owner_staff

logger = logging.getLogger(__name__)

DENIED_MESSAGE = feedback.ACTION_NOT_ALLOWED


@dataclass(frozen=True, slots=True)
class BotPgPageGate:
    allowed: bool
    user_message: str = ""
    staff: dict[str, Any] | None = None
    pg_client: Any = None


def _deny(message: str = DENIED_MESSAGE) -> BotPgPageGate:
    return BotPgPageGate(allowed=False, user_message=message)


async def authorize_bot_pg_page(
    session: AsyncSession | None,
    *,
    db_user: BotUser | None,
    page: str,
    owner_only: bool = False,
    callback_data: str | None = None,
    is_reseller_bot: bool = False,
) -> BotPgPageGate:
    """Allow a PG page only when the main admin's capabilities include it (and, if asked, the Owner)."""
    if session is None:
        return _deny(feedback.NOT_ADMIN)
    resolution = await resolve_bot_pg_family_identity(
        db_user=db_user,
        is_reseller_bot=is_reseller_bot,
        identity_tamper=callback_carries_identity_tamper(callback_data),
    )
    if isinstance(resolution, str):
        return _deny(feedback.NOT_ADMIN)
    staff = dict(resolution.staff)
    if owner_only and not is_explicit_owner_staff(staff):
        return _deny(feedback.SYSTEM_OWNER_REQUIRED)
    if not authorize_pg_page(staff, page).allowed:
        return _deny()
    try:
        pg_client, _as_owner = bot_pg_client_for_identity(resolution)
    except Exception:  # noqa: BLE001 - client construction can fail on any panel/config problem; fail closed
        logger.warning("bot pg page %s: client construction failed", page, exc_info=True)
        return _deny()
    return BotPgPageGate(allowed=True, staff=staff, pg_client=pg_client)
