"""Mini App home summary: how many services the customer has in this shop.

The home screen opens on every Mini App launch and shows no services, so it reads
one count and never calls the panel. Live usage stays on the services list and the
service detail screen.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import UserService
from app.services.service_scope import shop_services_clause


@dataclass(slots=True)
class HomeSummary:
    service_count: int

    def payload(self) -> dict[str, int]:
        return {"service_count": self.service_count}


async def customer_home_summary(session: AsyncSession, user_id: int, *, shop_id: int | None = None) -> HomeSummary:
    """The number of this customer's services in this shop (None: the platform)."""
    owned = (UserService.bot_user_id == int(user_id)) & shop_services_clause(shop_id)
    count = await session.scalar(select(func.count()).select_from(UserService).where(owned))
    return HomeSummary(service_count=int(count or 0))
