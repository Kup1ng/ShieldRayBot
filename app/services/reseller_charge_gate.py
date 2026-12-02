"""Shop charges at checkout and delivery of a shop's orders (new service, renewal, add-on).

Checkout: ``precheck_shop_sale`` refuses a sale that is out of the shop's scope or that the
shop's wallet cannot pay for right now. It is advisory; the binding check is the reservation.

Delivery, next to the order's own claim and in this order:

1. ``reserve_for_delivery`` before the panel call (commits the debit). On a shortfall it
   raises ``ShopChargePending``: no panel call is made and the order stays paid for a retry.
2. The panel call.
3. ``settle_for_delivery`` on success (may join the caller's commit), or
   ``finish_failed_delivery`` on failure: a refund only when the panel cannot hold the
   change, otherwise the charge goes to review and keeps the money.

Platform orders (no shop) are never charged; the shop is always the order's own ``reseller_id``.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Order, Plan, ServiceAddonPack
from app.services.db_safe import rollback_quiet
from app.services.reseller_catalog import assert_pack_in_shop_scope, assert_plan_in_shop_scope
from app.services.reseller_charge_alerts import schedule_sales_blocked_alert
from app.services.reseller_charges import (
    KIND_ADDON,
    KIND_NEW,
    KIND_RENEW,
    REFUNDED,
    ChargeSubject,
    ResellerWalletShortfall,
    charge_for_order,
    quote_charge,
    refund_charge,
    reserve_charge,
    review_charge,
    settle_charge,
)
from app.services.wallet import get_wallet_balance

logger = logging.getLogger(__name__)

SALES_PAUSED_MESSAGE = "خرید از این فروشگاه موقتاً ممکن نیست؛ کمی بعد دوباره تلاش کنید"
CUSTOM_NOT_SOLD_IN_SHOPS = "پلن دلخواه در این فروشگاه در دسترس نیست؛ یکی از پلن‌های آماده را انتخاب کنید"
REFUND_REASON = "برگشت هزینهٔ فروش؛ تحویل سفارش #{order_id} انجام نشد"


class ShopChargePending(ValueError):
    """The shop could not pay for this delivery yet; the paid order waits for a retry."""

    def __init__(self) -> None:
        super().__init__(
            "پرداخت شما ثبت شد؛ سرویس به‌محض آماده شدن فروشگاه تحویل می‌شود و نیازی به پرداخت دوباره نیست"
        )


async def new_order_subject(
    session: AsyncSession, reseller_id: int, plan: Plan, *, quantity: int = 1, is_custom: bool = False
) -> ChargeSubject:
    if is_custom:
        raise ValueError(CUSTOM_NOT_SOLD_IN_SHOPS)
    await assert_plan_in_shop_scope(session, reseller_id, plan)
    qty = max(1, int(quantity))
    return ChargeSubject(KIND_NEW, int(plan.price) * qty, plan_id=int(plan.id), quantity=qty)


async def renewal_subject(session: AsyncSession, reseller_id: int, plan: Plan) -> ChargeSubject:
    await assert_plan_in_shop_scope(session, reseller_id, plan)
    return ChargeSubject(KIND_RENEW, int(plan.price), plan_id=int(plan.id))


async def addon_subject(session: AsyncSession, reseller_id: int, pack: ServiceAddonPack) -> ChargeSubject:
    await assert_pack_in_shop_scope(session, reseller_id, pack)
    return ChargeSubject(KIND_ADDON, int(pack.price), addon_pack_id=int(pack.id))


async def precheck_shop_sale(session: AsyncSession, reseller_id: int | None, subject: ChargeSubject) -> int:
    """Refuse a sale the shop cannot pay for now; the shop's owner is alerted (throttled).

    Returns the shop's cost for the sale (0 for the platform), the floor below which no automatic
    discount may take the customer's price.
    """
    if not reseller_id:
        return 0
    _percent, cost = await quote_charge(session, int(reseller_id), subject)
    if cost <= 0:
        return 0
    if await get_wallet_balance(session, int(reseller_id), shop_id=None) >= cost:
        return int(cost)
    logger.info("shop sale refused for wallet shortfall shop=%s cost=%s", reseller_id, cost)
    schedule_sales_blocked_alert(int(reseller_id))
    raise ValueError(SALES_PAUSED_MESSAGE)


async def reserve_for_delivery(
    session: AsyncSession, order: Order, build_subject: Callable[[int], Awaitable[ChargeSubject]]
) -> int | None:
    """Take the shop's cost before the panel call; returns the charged order's id, None for the platform.

    A retry reuses the order's open or settled charge without pricing or scoping it again, so a
    plan the Owner took out of scope later cannot strand money already taken. The id (not the
    row) is what the later steps take, so a rollback in the caller's failure path cannot leave
    them reading an expired object.
    """
    if not order.reseller_id:
        return None
    order_id, reseller_id = int(order.id), int(order.reseller_id)
    existing = await charge_for_order(session, order_id)
    if existing is not None and existing.status != REFUNDED:
        return order_id
    subject = await build_subject(reseller_id)
    try:
        await reserve_charge(session, order_id=order_id, reseller_id=reseller_id, subject=subject)
    except ResellerWalletShortfall as exc:
        logger.warning("shop delivery waits for wallet top-up order=%s shop=%s", order_id, exc.reseller_id)
        schedule_sales_blocked_alert(exc.reseller_id)
        raise ShopChargePending() from exc
    return order_id


async def settle_for_delivery(session: AsyncSession, charged_order_id: int | None, *, commit: bool = True) -> None:
    if charged_order_id is not None:
        await settle_charge(session, charged_order_id, commit=commit)


async def finish_failed_delivery(
    session: AsyncSession, charged_order_id: int | None, *, panel_may_hold: bool
) -> None:
    """After a failed panel step: refund only when the panel cannot hold the change."""
    if charged_order_id is None:
        return
    try:
        if not session.is_active:
            await rollback_quiet(session)
        if panel_may_hold:
            await review_charge(session, charged_order_id)
        else:
            await refund_charge(
                session, charged_order_id, reason=REFUND_REASON.format(order_id=charged_order_id)
            )
    except SQLAlchemyError:
        # The charge stays reserved with its money held; a retry reuses it, never a blind refund.
        logger.warning("shop charge after failed delivery did not commit order=%s", charged_order_id, exc_info=True)
        await rollback_quiet(session)
