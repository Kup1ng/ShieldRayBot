"""Data of the reseller edit screen for the React panel (profile, permissions, wallet).

Only the platform owner opens it. Passwords and hashes are never returned.
"""

from __future__ import annotations

import secrets
from collections.abc import Mapping
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import BotUser, ResellerProfile
from app.services.account_hold_actions import shop_hold_panel
from app.services.account_hold_payload import panel_hold_payload
from app.services.authz import resolve_shop_permissions_from_profile
from app.services.color_tags import color_tags_for_ui, normalize_color_tag
from app.services.miniapp_shop import shop_miniapp_state
from app.services.resellers import FEATURE_PERMS

NONCE_BYTES = 8


def _profile_block(profile: ResellerProfile) -> dict[str, Any]:
    return {
        "web_username": profile.web_username,
        "bot_username": profile.bot_username,
        "bot_admin_ids": profile.bot_admin_ids or "",
        "is_active": bool(profile.is_active),
    }


async def load_shop(session: AsyncSession, user_id: int) -> tuple[BotUser, ResellerProfile] | None:
    user = await session.get(BotUser, user_id)
    profile = (await session.execute(select(ResellerProfile).where(ResellerProfile.user_id == user_id))).scalar_one_or_none()
    return (user, profile) if user is not None and profile is not None else None


async def edit_payload(
    session: AsyncSession,
    user_id: int,
    *,
    miniapp_status_text: Mapping[str, str],
    staff: dict[str, Any],
) -> dict[str, Any] | None:
    """Everything the edit screen shows for one shop owner; ``None`` when there is no such shop.

    While an account hold is open, saving the form cannot switch the shop on; ``account_hold``
    says so and offers the release instead.
    """
    shop = await load_shop(session, user_id)
    if shop is None:
        return None
    user, profile = shop
    return {
        "user": {
            "id": int(user.id),
            "name": user.full_name or user.username or "",
            "telegram_id": user.telegram_id,
            "role": user.role,
            "wallet_balance": int(user.wallet_balance or 0),
            "color_tag": normalize_color_tag(user.color_tag),
        },
        "profile": _profile_block(profile),
        "feature_perms": [{"key": key, "label": label} for key, label in FEATURE_PERMS],
        "selected_perms": list(resolve_shop_permissions_from_profile(profile) or []),
        "miniapp_status": miniapp_status_text[await shop_miniapp_state(session, profile)],
        "color_tags": [{"key": tag["key"], "title": tag["title_fa"]} for tag in color_tags_for_ui()],
        "topup_nonce": secrets.token_hex(NONCE_BYTES),
        "account_hold": panel_hold_payload(await shop_hold_panel(session, staff, user_id)),
    }
