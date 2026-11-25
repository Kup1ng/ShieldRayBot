"""Plan-scope setting fields («پلن‌ها») in the React settings forms: the plans to choose from.

The field's value stays the stored scope (``all`` or plan ids with commas); this adds the plans
the shop sells as the field's options, so a shop never sees a plan outside its own scope.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.plan_scope import plan_choices

PLAN_FIELD_KIND = "plans"


async def attach_plan_choices(session: AsyncSession, groups: list[dict[str, Any]], *, shop_id: int | None) -> None:
    """Fill ``options`` of every plan-scope field in ``groups`` (one query, only when there is one)."""
    fields = [field for group in groups for field in group["fields"] if field["kind"] == PLAN_FIELD_KIND]
    if not fields:
        return
    options = [{"value": str(choice.plan_id), "label": choice.name} for choice in await plan_choices(session, shop_id)]
    for field in fields:
        field["options"] = options
