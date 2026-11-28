"""Data the React campaigns, funnel and broadcast pages show.

Callers resolve the shop and check permissions first; these functions only read that scope and
return JSON-ready dicts with exactly the fields the screens use.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import TargetedCampaign
from app.services.campaigns import AUDIENCES, RECIPIENT_LIMIT, audience_count, campaign_progress_map
from app.services.db_safe import rollback_quiet
from app.services.marketing_nav import BROADCAST, CAMPAIGNS, SHOP_BROADCAST, group_message_page, marketing_sections
from app.services.ux20 import FUNNEL_STEPS, funnel_summary

logger = logging.getLogger(__name__)

CAMPAIGN_LIST_LIMIT = 50
# Group messages have their own sidebar entry.
GROUP_MESSAGE_SECTIONS = frozenset({BROADCAST, SHOP_BROADCAST})
FUNNEL_DAYS = 7
DEFAULT_AUDIENCE = "trial"
DEFAULT_DAYS = 7

CAMPAIGN_STATUS_LABELS = {
    "draft": "پیش‌نویس",
    "running": "در حال ارسال",
    "paused": "متوقف",
    "completed": "تکمیل‌شده",
    "review": "تکمیل با موارد نیازمند بررسی",
}
RECIPIENT_STATUS_LABELS = {
    "pending": "در صف",
    "sending": "در حال ارسال",
    "sent": "ارسال‌شده",
    "failed": "ناموفق",
    "skipped": "حذف‌شده از ارسال",
    "review": "نتیجه نامشخص",
}
# Campaigns the panel did not create from an audience pick carry a fixed title.
SPECIAL_AUDIENCE_LABELS = {
    "catalog_discount": "اطلاع‌رسانی تغییر قیمت",
    "selected": "پیام به کاربران تست",
}
CAMPAIGN_CONTROLLABLE = ("draft", "paused", "running")


def marketing_tabs(staff: Mapping[str, Any]) -> list[dict[str, str]]:
    """The shared tab strip: only sections the staff member can open.

    Group messages have their own sidebar entry, so the strip of the marketing pages leaves them out; so are
    campaigns for staff who open them from the group-message page.
    """
    hidden = GROUP_MESSAGE_SECTIONS | ({CAMPAIGNS} if group_message_page(staff) else set())
    return [{"key": s.key, "label": s.label, "href": s.href} for s in marketing_sections(staff) if s.key not in hidden]


def _audience_title(audience: str) -> str:
    return SPECIAL_AUDIENCE_LABELS.get(audience) or AUDIENCES.get(audience, audience)


def _campaign_row(row: TargetedCampaign, progress: dict[str, int]) -> dict[str, Any]:
    return {
        "id": int(row.id),
        "audience_title": _audience_title(row.audience),
        "status": row.status,
        "status_label": CAMPAIGN_STATUS_LABELS.get(row.status, row.status),
        "text": row.text,
        "progress": [
            {"status": status, "label": RECIPIENT_STATUS_LABELS.get(status, status), "count": int(count)}
            for status, count in progress.items()
        ],
        "has_review": bool(progress.get("review")),
        "can_control": row.status in CAMPAIGN_CONTROLLABLE,
    }


async def campaigns_page(
    session: AsyncSession, *, scope: int | None, audience: str, days: int
) -> dict[str, Any]:
    """Audience preview plus the shop's newest campaigns; ``ValueError`` for a bad audience or range."""
    count = await audience_count(session, shop_id=scope, audience=audience, days=days)
    owner = TargetedCampaign.reseller_id.is_(None) if scope is None else TargetedCampaign.reseller_id == int(scope)
    rows = list(
        (
            await session.scalars(
                select(TargetedCampaign).where(owner).order_by(TargetedCampaign.id.desc()).limit(CAMPAIGN_LIST_LIMIT)
            )
        ).all()
    )
    # Progress is read only for campaigns already scoped to this shop, never by a bare id.
    progress = await campaign_progress_map(session, [row.id for row in rows])
    return {
        "audiences": [{"value": key, "label": label} for key, label in AUDIENCES.items()],
        "audience": audience,
        "days": days,
        "count": count,
        "limit": RECIPIENT_LIMIT,
        "campaigns": [_campaign_row(row, progress[int(row.id)]) for row in rows],
    }


async def funnel_counts(session: AsyncSession, *, scope: int | None) -> dict[str, int]:
    """Step counts of the last week; a failing read shows zeros rather than an error page."""
    try:
        counts = await funnel_summary(session, reseller_id=scope, days=FUNNEL_DAYS)
    except Exception:
        logger.exception("funnel_summary failed reseller_id=%s", scope)
        await rollback_quiet(session)
        counts = {}
    return {step: int((counts or {}).get(step) or 0) for step in FUNNEL_STEPS}
