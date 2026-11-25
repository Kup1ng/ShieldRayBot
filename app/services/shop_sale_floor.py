"""What a shop pays the Owner for one of its orders: the lowest price an automatic reduction may leave.

Automatic discount rules and personal coupons never take a shop's order below this cost, so a
shop never sells at a loss because of them. Platform orders have no floor (0). The cost is
quoted now from the order's own plan or pack, the same way ``precheck_shop_sale`` quotes it.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Order, Plan, ServiceAddonPack
from app.services.cashback import EVENT_ADDON, EVENT_RENEW, order_event
from app.services.reseller_charges import KIND_ADDON, KIND_NEW, KIND_RENEW, ChargeSubject, quote_charge
from app.services.service_addons import parse_addon_note


async def _plan_subject(session: AsyncSession, order: Order, kind: str) -> ChargeSubject | None:
    plan = await session.get(Plan, int(order.plan_id)) if order.plan_id else None
    if plan is None:
        return None
    quantity = max(1, int(order.quantity or 1)) if kind == KIND_NEW else 1
    return ChargeSubject(kind, int(plan.price) * quantity, plan_id=int(plan.id), quantity=quantity)


async def _addon_subject(session: AsyncSession, order: Order) -> ChargeSubject | None:
    parsed = parse_addon_note(order.note)
    pack = await session.get(ServiceAddonPack, parsed[0]) if parsed else None
    if pack is None:
        return None
    return ChargeSubject(KIND_ADDON, int(pack.price), addon_pack_id=int(pack.id))


async def order_cost_floor(session: AsyncSession, order: Order) -> int:
    """The shop's cost of ``order`` now (0 for the platform or an order it cannot price)."""
    if not order.reseller_id:
        return 0
    event = order_event(order)
    if event == EVENT_ADDON:
        subject = await _addon_subject(session, order)
    else:
        subject = await _plan_subject(session, order, KIND_RENEW if event == EVENT_RENEW else KIND_NEW)
    if subject is None:
        return 0
    _percent, cost = await quote_charge(session, int(order.reseller_id), subject)
    return max(0, int(cost))
