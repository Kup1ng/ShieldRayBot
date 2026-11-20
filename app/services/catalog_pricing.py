"""Quote shop prices without changing stored catalog prices or existing orders."""
from __future__ import annotations

import html
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CatalogDiscount, Plan, ServiceAddonPack
from app.services.formatting import format_toman
from app.services.gift_codes import expiry_input, utc
from app.services.reseller_catalog import in_scope_plan_ids, shop_sale_prices

MAX_PRICE = 2_000_000_000
PRODUCT_NOT_IN_SHOP = "محصول این فروشگاه نیست"
MAX_ACTIVE_DISCOUNTS = 100
ProductKind = Literal["fixed", "custom", "addon"]


@dataclass(frozen=True, slots=True)
class PriceTarget:
    amount: int
    kind: ProductKind = "fixed"
    plan_id: int | None = None
    category_id: int | None = None
    is_trial: bool = False


@dataclass(frozen=True, slots=True)
class PriceQuote:
    price: int
    original_price: int | None = None
    ends_at: datetime | None = None

    def payload(self) -> dict[str, int | str | None]:
        return {
            "price": self.price,
            "original_price": self.original_price,
            "discount_ends_at": self.ends_at.isoformat() if self.ends_at else None,
        }


async def active_discounts(session: AsyncSession, *, shop_id: int | None) -> list[CatalogDiscount]:
    now = datetime.now(timezone.utc)
    return list((await session.scalars(select(CatalogDiscount).where(
        CatalogDiscount.shop_key == (shop_id or 0),
        CatalogDiscount.reseller_id == shop_id,
        CatalogDiscount.is_active.is_(True),
        or_(CatalogDiscount.ends_at.is_(None), CatalogDiscount.ends_at > now),
    ).order_by(CatalogDiscount.id).limit(MAX_ACTIVE_DISCOUNTS))).all())


def matches(rule: CatalogDiscount, target: PriceTarget) -> bool:
    return {
        "all": True,
        "fixed": target.kind == "fixed",
        "plan": target.kind == "fixed" and rule.plan_id is not None and rule.plan_id == target.plan_id,
        "category": target.category_id is not None and rule.category_id == target.category_id,
    }.get(rule.scope, False)


def reduced_price(amount: int, rule: CatalogDiscount) -> int:
    reduction = amount * rule.reduction_value // 100 if rule.reduction_kind == "percent" else rule.reduction_value
    return max(0, amount - reduction)


def quote_price(target: PriceTarget, rules: list[CatalogDiscount], *, now: datetime | None = None) -> PriceQuote:
    if type(target.amount) is not int or not 0 <= target.amount <= MAX_PRICE:
        raise ValueError("قیمت نامعتبر است")
    if target.is_trial:
        return PriceQuote(target.amount)
    now = utc(now or datetime.now(timezone.utc))
    applicable = [r for r in rules if r.is_active and matches(r, target) and (r.ends_at is None or utc(r.ends_at) > now)]
    # Overlapping adjustments never stack within a mode; choose the customer's best price.
    base = min([target.amount] + [reduced_price(target.amount, r) for r in applicable if r.mode == "permanent"])
    offers = [(reduced_price(base, r), r.id or 0, r) for r in applicable if r.mode == "temporary"]
    if not offers:
        return PriceQuote(base)
    price, _, rule = min(offers, key=lambda item: item[:2])
    return PriceQuote(price, base if price < base else None, utc(rule.ends_at) if price < base and rule.ends_at else None)


def product_target(product: Plan | ServiceAddonPack, *, amount: int | None = None) -> PriceTarget:
    """``amount`` is the price before campaigns: a shop's own sale price, else the stored price."""
    return PriceTarget(
        amount=product.price if amount is None else amount,
        kind="addon" if isinstance(product, ServiceAddonPack) else "fixed",
        plan_id=product.id if isinstance(product, Plan) else None,
        category_id=product.category_id,
        is_trial=bool(getattr(product, "is_trial", False)),
    )


async def _list_prices(
    session: AsyncSession, products: list[Plan | ServiceAddonPack], *, shop_id: int | None
) -> dict[int, int]:
    """``id(product) -> price before campaigns``; refuses anything this context does not sell.

    The platform sells its own products at their price. A shop sells the Owner's plans in its
    scope at its own sale price and the Owner's packs at the Owner's price.
    """
    if any(product.owner_reseller_id is not None for product in products):
        raise ValueError(PRODUCT_NOT_IN_SHOP)
    if shop_id is None:
        return {id(product): int(product.price) for product in products}
    plans = [product for product in products if isinstance(product, Plan)]
    bound = {int(p.plan_id) for p in products if isinstance(p, ServiceAddonPack) and p.plan_id is not None}
    in_scope = await in_scope_plan_ids(session, int(shop_id), {int(plan.id) for plan in plans} | bound)
    for product in products:
        plan_id = product.id if isinstance(product, Plan) else product.plan_id
        if plan_id is not None and int(plan_id) not in in_scope:
            raise ValueError(PRODUCT_NOT_IN_SHOP)
    sale = await shop_sale_prices(session, int(shop_id), plans)
    return {
        id(product): sale[int(product.id)] if isinstance(product, Plan) else int(product.price)
        for product in products
    }


async def quote_product(session: AsyncSession, product: Plan | ServiceAddonPack, *, shop_id: int | None) -> PriceQuote:
    amount = (await _list_prices(session, [product], shop_id=shop_id))[id(product)]
    quote = quote_price(product_target(product, amount=amount), await active_discounts(session, shop_id=shop_id))
    product.__dict__["catalog_quote"] = quote
    return quote


async def annotate_prices(session: AsyncSession, products: list[Plan | ServiceAddonPack], *, shop_id: int | None) -> None:
    if not products:
        return
    amounts = await _list_prices(session, products, shop_id=shop_id)
    rules = await active_discounts(session, shop_id=shop_id)
    for product in products:
        product.__dict__["catalog_quote"] = quote_price(product_target(product, amount=amounts[id(product)]), rules)


def displayed_quote(product: Plan | ServiceAddonPack) -> PriceQuote:
    return product.__dict__.get("catalog_quote", PriceQuote(product.price))


def sale_price(product: Plan | ServiceAddonPack) -> int:
    return displayed_quote(product).price


def price_html(quote: PriceQuote, currency: str = "تومان") -> str:
    current = html.escape(format_toman(quote.price, currency))
    if quote.original_price is None:
        return f"<b>{current}</b>"
    previous = html.escape(format_toman(quote.original_price, currency))
    deadline = html.escape(expiry_input(quote.ends_at) + " (تهران)") if quote.ends_at else ""
    return f"<s>{previous}</s> ← <b>{current}</b>\nتخفیف تا {deadline}"


def assert_expected_price(quote: PriceQuote, expected_price: int | None) -> None:
    if expected_price is None:
        return
    if type(expected_price) is not int or not 0 <= expected_price <= MAX_PRICE:
        raise ValueError("قیمت تأییدشده نامعتبر است")
    if quote.price != expected_price:
        raise ValueError("قیمت تغییر کرده است؛ صفحه را تازه کنید و دوباره تأیید کنید")
