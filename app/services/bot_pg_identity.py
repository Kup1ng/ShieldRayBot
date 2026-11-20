"""Telegram identity for the bot's PasarGuard management family.

Only the Owner on the main bot may use the PasarGuard user, node, host, template and
group tools, and only through the main admin's own capabilities. A shop bot, a shop
owner and anyone else resolve to a denial reason. Callback data may carry a resource id
only; identity fields in it are treated as tampering.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.db.models import BotUser
from app.services.authz import AuthzContext, authz_from_staff
from app.services.platform_identity import bot_owner_staff, is_bot_owner

# Client-supplied fields that would try to choose an identity or a scope.
_TAMPER_NEEDLES = (
    "pg_username",
    "pg_admin",
    "parent_id",
    "web_owner",
    "principal_id",
    "depth=",
)


@dataclass(frozen=True)
class BotPgIdentity:
    """The resolved Owner: a web-shaped staff dict with the main admin's live capabilities."""

    staff: dict[str, Any]
    authz: AuthzContext
    channel: str = "owner"


def callback_carries_identity_tamper(callback_data: str | None) -> bool:
    """True when callback data tries to inject identity or scope fields."""
    if not callback_data:
        return False
    lowered = str(callback_data).lower()
    return any(needle in lowered for needle in _TAMPER_NEEDLES)


async def resolve_bot_pg_family_identity(
    *,
    db_user: BotUser | None,
    is_reseller_bot: bool,
    identity_tamper: bool,
) -> BotPgIdentity | str:
    """The Owner's identity for the PasarGuard family, or a denial reason string."""
    if db_user is None:
        return "unauthenticated"
    if identity_tamper:
        return "identity_tamper"
    if is_reseller_bot:
        return "shop_bot_isolated"
    if not is_bot_owner(db_user, is_reseller_bot=False):
        return "not_owner"
    from app.services.pg_access import enrich_platform_admin_staff

    staff = await enrich_platform_admin_staff(bot_owner_staff(db_user))
    return BotPgIdentity(staff=staff, authz=authz_from_staff(staff))


def bot_pg_client_for_identity(identity: BotPgIdentity) -> tuple[Any, bool]:
    """The main admin's client, and whether that admin is a full PasarGuard owner."""
    from app.services.pasarguard import get_pg

    return get_pg(), bool(identity.staff.get("pg_is_owner"))
