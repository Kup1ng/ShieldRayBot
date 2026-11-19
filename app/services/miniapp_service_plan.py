"""What a customer bought, for the Mini App service page: the plan's type, length and volume."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Plan, PlanCategory


@dataclass(slots=True)
class PurchasedPlan:
    """``category`` is the plan's category name (the «نوع سرویس»); ``gb`` None means unlimited."""

    name: str
    category: str | None
    days: int | None
    gb: float | None

    def payload(self) -> dict:
        return asdict(self)


async def purchased_plan(session: AsyncSession, plan_id: int | None) -> PurchasedPlan | None:
    """The plan a service was bought or last renewed with, or None for a service without one."""
    if not plan_id:
        return None
    row = (
        await session.execute(
            select(Plan.name, Plan.duration_days, Plan.data_limit_gb, PlanCategory.name)
            .outerjoin(PlanCategory, Plan.category_id == PlanCategory.id)
            .where(Plan.id == int(plan_id))
        )
    ).first()
    if row is None:
        return None
    name, days, gb, category = row
    return PurchasedPlan(
        name=str(name or ""),
        category=str(category) if category else None,
        days=int(days) if days and int(days) > 0 else None,
        gb=float(gb) if gb is not None and float(gb) > 0 else None,
    )
