from __future__ import annotations

import json
import logging
import math
import re
import secrets
import string
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from sqlalchemy import ColumnElement, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.services.auto_renew_offer import queue_auto_renew_offer
from app.services.custom_plans import discard_unsold_custom_plan
from app.services.db_safe import rollback_and_reload, rollback_quiet
from app.services.panel_user_note import build_panel_user_note
from app.services.funnel_events import STEP_DELIVERED, STEP_RECEIPT, record_order_funnel
from app.services.catalog_pricing import PriceTarget, active_discounts, annotate_prices, assert_expected_price, displayed_quote, quote_price, quote_product, sale_price
from app.db.models import (
    BotUser,
    ChargeCode,
    DiscountCode,
    Order,
    OrderStatus,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Plan,
    TrialClaim,
    UserService,
    WalletTransaction,
)
from app.services.open_psp_checkouts import open_psp_checkouts, reusable_psp_payment
from app.services.pg_read_resilience import outside_web_read_budget
from app.services.payment_decision_audit import ACTION_APPROVE, ACTION_REJECT, record_payment_decision
from app.services.pasarguard import (
    PasarGuardError,
    explain_missing_group,
    extract_sub_token,
    get_pg,
    is_hard_panel_rejection,
    parse_group_ids,
    user_subscription_url,
)
from app.services.purchase_contact import CONTACT_REQUIRED_MESSAGE, purchase_contact_needed, require_purchase_contact
from app.services.random_discounts import apply_random_discount
from app.services.service_scope import assert_service_in_shop
from app.services.service_addons import AddonPendingReview
from app.services.shop_sale_floor import order_cost_floor
from app.services.order_discounts import record_code_discount, release_order_discounts
from app.services.discount_rules import apply_automatic_discounts, release_rule_discount, replace_rule_with_code
from app.services.trial_guard import assert_trial_account_age
from app.services.shop_membership import ensure_member
from app.services.cashback import grant_after_delivery
from app.services.coupon_programs import issue_after_delivery, issue_referral_reward
from app.services.cashback_topup import grant_after_topup
from app.services.referral_scope import is_referral_of_shop
from app.services.reseller_charge_gate import (
    CUSTOM_NOT_SOLD_IN_SHOPS,
    ShopChargePending,
    finish_failed_delivery,
    new_order_subject,
    precheck_shop_sale,
    renewal_subject,
    reserve_for_delivery,
    settle_for_delivery,
)
from app.services.reseller_catalog import is_sellable_plan, sellable_plan_clause
from app.services.reseller_charges import settle_charge
from app.services.service_period import clear_period_start, record_period_start
from app.services.staff_audit import StaffActor
from app.services.wallet import credit_wallet, debit_wallet

logger = logging.getLogger(__name__)


def _order_note(order: Order | None) -> str:
    return ((order.note if order else None) or "").strip()


def is_mutation_order_note(note: str | None) -> bool:
    """True when ``service_id`` is a target to mutate, not a newly minted service."""
    n = (note or "").strip()
    return n.startswith("renew:") or n.startswith("svc_addon:")


def is_addon_order_note(note: str | None) -> bool:
    return (note or "").strip().startswith("svc_addon:")


@outside_web_read_budget
async def fulfill_paid_order(
    session: AsyncSession, order: Order, *, attempt: DeliveryAttempt | None = None
) -> Order:
    """Route a PAID order to renew / addon / new-mint delivery.

    Callers that previously used ``deliver_order`` for PAID recovery must use
    this helper — addon/renew orders already have ``service_id`` set and
    ``deliver_order`` would falsely seal them as delivered.
    """
    note = _order_note(order)
    if note.startswith("renew:"):
        if not (order.service_id and order.plan_id):
            raise ValueError("سفارش تمدید ناقص است")
        service = await session.get(UserService, order.service_id)
        plan = await session.get(Plan, order.plan_id)
        if not service or not plan:
            raise ValueError("سرویس یا پلن تمدید یافت نشد")
        return await _apply_renewal_noting_outcome(
            session, order, service, plan, attempt=attempt, reset_traffic=note.endswith(":auto")
        )
    if is_addon_order_note(note):
        from app.services.service_addons import apply_service_addon

        return await apply_service_addon(session, order)
    return await deliver_order(session, order, attempt=attempt)


async def _apply_renewal_noting_outcome(
    session: AsyncSession, order: Order, service: UserService, plan: Plan,
    *, attempt: DeliveryAttempt | None, reset_traffic: bool,
) -> Order:
    """Apply a renewal; an unknown panel outcome marks ``attempt`` so no caller refunds it."""
    # Local import: service_renewals imports this module.
    from app.services.service_renewals import RenewalPendingReview

    try:
        return await apply_renewal(session, order, service, plan, reset_traffic=reset_traffic)
    except RenewalPendingReview:
        if attempt is not None:
            attempt.panel_may_hold_account = True
        raise


async def _referred_buyer(session: AsyncSession, order: Order) -> BotUser | None:
    """The buyer when ``order`` is a paid, non-trial purchase in the shop that referred them."""
    if is_mutation_order_note(_order_note(order)) or int(order.amount or 0) <= 0:
        return None
    # Prefer already-loaded relationship; never trigger async lazy-load.
    buyer = order.__dict__.get("user")
    if buyer is None:
        buyer = await session.get(BotUser, order.user_id)
    shop_id = int(order.reseller_id) if order.reseller_id else None
    # Only a purchase in the shop the referral was made in pays that shop's bonus.
    if not buyer or not is_referral_of_shop(buyer, shop_id):
        return None
    if order.plan_id:
        from app.db.models import Plan

        plan = await session.get(Plan, int(order.plan_id))
        if plan is not None and bool(getattr(plan, "is_trial", False)):
            return None
    return buyer


async def _issue_referrer_coupon(session: AsyncSession, order: Order) -> None:
    """Best effort after delivery: the referrer's coupon for the friend's first purchase."""
    try:
        buyer = await _referred_buyer(session, order)
        referrer = await session.get(BotUser, int(buyer.referred_by_id)) if buyer is not None else None
    except Exception:  # noqa: BLE001 - optional reward after a committed delivery; logged and rolled back
        logger.warning("referrer coupon lookup failed order=%s", order.id, exc_info=True)
        await rollback_and_reload(session, order)
        return
    if buyer is not None and referrer is not None:
        shop_id = int(order.reseller_id) if order.reseller_id else None
        await issue_referral_reward(session, referrer=referrer, buyer=buyer, shop_id=shop_id, keep=(order,))


async def _maybe_pay_referral_bonus(session: AsyncSession, order: Order) -> None:
    """Credit referrer wallet once after invitee's first successful purchase delivery.

    Reads ``referral_bonus`` from the same shop scope as the order. Credits the
    matching purse (shop wallet or platform) so shop bonuses cannot mint
    spendable platform balance. Skips renewals, reseller fees, trials, and
    zero-amount orders. Idempotent via wallet reason.
    """
    buyer = await _referred_buyer(session, order)
    if buyer is None:
        return
    shop_id = int(order.reseller_id) if order.reseller_id else None
    from app.services.users import get_setting

    # 0 pins the platform's setting; None would read the settings of the bot in use.
    raw = await get_setting(
        session, "referral_bonus", "0", reseller_id=shop_id or 0
    )
    try:
        bonus = int(str(raw or "0").replace(",", "").strip() or "0")
    except ValueError:
        bonus = 0
    if bonus <= 0:
        return
    reason = f"referral:{int(buyer.id)}"
    existing = (
        await session.execute(
            select(WalletTransaction.id)
            .where(
                WalletTransaction.user_id == int(buyer.referred_by_id),
                WalletTransaction.reason == reason,
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return
    referrer = await session.get(BotUser, int(buyer.referred_by_id))
    if not referrer:
        return
    buyer_id, referrer_id = int(buyer.id), int(referrer.id)  # readable after a rollback below
    try:
        await credit_wallet(
            session, referrer, bonus, reason, shop_id=shop_id
        )
    except Exception:
        # A failed ledger write leaves the shared session unusable, and the caller goes on to the
        # loyalty and cashback steps of the same order: roll back and reload the order for them.
        logger.warning("referral bonus failed buyer=%s referrer=%s", buyer_id, referrer_id, exc_info=True)
        await rollback_and_reload(session, order)


DEFAULT_USERNAME_PATTERN = "{prefix}_{random}{suffix}"
DEFAULT_USERNAME_PREFIX = "clk"
# PasarGuard answers 409 when the username exists; nothing is created.
USERNAME_TAKEN_STATUS = 409
# Longest buyer-chosen name; a taken name keeps this length after its random ending.
CHOSEN_NAME_MAX_LENGTH = 20
CHOSEN_NAME_ENDING_LENGTH = 4


def _random_alnum(length: int = 8) -> str:
    alphabet = string.ascii_lowercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def chosen_name_variant(name: str) -> str:
    """The buyer's name with a short random ending, for when the name is taken."""
    keep = CHOSEN_NAME_MAX_LENGTH - CHOSEN_NAME_ENDING_LENGTH - 1
    return f"{name[:keep]}_{_random_alnum(CHOSEN_NAME_ENDING_LENGTH)}"


PG_USERNAME_MIN_LENGTH = 3
PG_USERNAME_MAX_LENGTH = 32
_PG_USERNAME_ALLOWED = frozenset(string.ascii_letters + string.digits + "_")
# PasarGuard refuses two special characters in a row («a__b») with HTTP 422.
_REPEATED_SEPARATORS = re.compile(r"_{2,}")


def _single_separators(name: str) -> str:
    return _REPEATED_SEPARATORS.sub("_", name).strip("_")


def _sanitize_naming_username(raw: str | None, *, fallback: str) -> str:
    """Strip @ and keep only characters the panel accepts in usernames."""
    cleaned = "".join(
        ch for ch in (raw or "").strip().lstrip("@") if ch in _PG_USERNAME_ALLOWED
    )
    return cleaned or fallback


def _fit_panel_username(built: str, *, keep_unique: bool) -> str:
    """Coerce a rendered pattern into the panel's ``[A-Za-z0-9_]{3,32}`` format, one «_» at a time.

    Admin patterns can contain ``.``/``-``/spaces or a fractional ``{plan_volume}``
    (``0.5``), and ``{username}`` alone can be too short; the panel rejects those
    with HTTP 422. A random tail keeps names unique when the pattern has no
    per-purchase variable.
    """
    name = "".join(ch if ch in _PG_USERNAME_ALLOWED else "_" for ch in built.strip())
    # Replaced characters next to a separator, a Telegram username such as «ali__x» or an empty
    # {prefix}/{suffix} leave «__» or a dangling «_»; the panel refuses the first.
    name = _single_separators(name)
    if keep_unique:
        name = f"{name}_{_random_alnum(4)}" if name else _random_alnum(8)
    if len(name) > PG_USERNAME_MAX_LENGTH:
        tail = name[-8:]
        # The cut can put a separator on both sides of the join.
        name = _single_separators(name[: PG_USERNAME_MAX_LENGTH - len(tail)] + tail)
    if not name:
        name = _random_alnum(8)
    elif len(name) < PG_USERNAME_MIN_LENGTH:
        name = f"{name}_{_random_alnum(PG_USERNAME_MIN_LENGTH)}"[:PG_USERNAME_MAX_LENGTH]
    return name


def _random_username(
    prefix: str = DEFAULT_USERNAME_PREFIX,
    suffix: str = "",
    pattern: str | None = None,
    *,
    user_id: str | int | None = None,
    username: str | None = None,
    plan_volume: str = "unlimited",
    plan_unit: str = "GB",
    chosen_name: str | None = None,
) -> str:
    """Build a PG username from prefix/suffix or an optional pattern.

    Pattern placeholders come from the shared naming-domain catalog.

    ``user_id`` fills ``{id}``. For order delivery callers pass ``order.id``
    (matches UI / message_variables catalog: شناسه سفارش).  That value must
    not be used as a ``BotUser`` primary key — pass ``buyer_id`` / ``user``
    separately for ``{username}``.
    """
    random_part = chosen_name or _random_alnum(8)
    id_part = "" if user_id is None else str(user_id)
    prefix = (prefix or "").strip()
    suffix = suffix or ""
    if chosen_name and "{random}" not in (pattern or ""):
        # A pattern without {random} would drop the buyer's name; use the default shape.
        pattern = DEFAULT_USERNAME_PATTERN
    if pattern and pattern.strip():
        from app.services.message_variables import DOMAIN_NAMING, render_message_template

        built = render_message_template(
            pattern,
            domain=DOMAIN_NAMING,
            prefix=prefix,
            random=random_part,
            suffix=suffix,
            id=id_part,
            username=_sanitize_naming_username(username, fallback=id_part),
            plan_volume=plan_volume,
            plan_unit=plan_unit,
            html=False,
        ).strip()
        if built and "{" not in built:
            is_per_purchase = "{random}" in pattern or "{id}" in pattern
            return _fit_panel_username(built, keep_unique=not is_per_purchase)
    base = f"{prefix}_{random_part}" if prefix else random_part
    return _fit_panel_username(f"{base}{suffix}" if suffix else base, keep_unique=False)


def resolve_username_naming(
    settings: dict[str, str],
    *,
    plan_prefix: str | None = None,
    plan_suffix: str | None = None,
    plan_pattern: str | None = None,
) -> tuple[str, str, str]:
    """Merge optional per-plan overrides with global settings.

    Empty / None plan fields inherit the matching global setting. A global
    prefix the admin saved as empty means "no prefix"; the built-in default
    applies only when the setting was never stored.
    """

    def _pick(plan_val: str | None, key: str, default: str) -> str:
        raw = (plan_val or "").strip()
        if raw:
            return raw
        return (settings.get(key) or default).strip() or default

    plan_prefix_value = (plan_prefix or "").strip()
    if plan_prefix_value:
        prefix = plan_prefix_value
    else:
        prefix = str(settings.get("pg_username_prefix", DEFAULT_USERNAME_PREFIX) or "").strip()
    suffix = _pick(plan_suffix, "pg_username_suffix", "")
    pattern = _pick(
        plan_pattern,
        "pg_username_pattern",
        "{prefix}_{random}{suffix}",
    ) or "{prefix}_{random}{suffix}"
    if not pattern.strip():
        pattern = (settings.get("pg_username_vars") or "").strip() or "{prefix}_{random}{suffix}"
    return prefix, suffix, pattern


def naming_from_plan(plan: object | None) -> tuple[str | None, str | None, str | None]:
    if plan is None:
        return None, None, None
    return (
        getattr(plan, "pg_username_prefix", None),
        getattr(plan, "pg_username_suffix", None),
        getattr(plan, "pg_username_pattern", None),
    )


def parse_naming_form(
    form,
    *,
    prefix_key: str = "pg_username_prefix",
    suffix_key: str = "pg_username_suffix",
    pattern_key: str = "pg_username_pattern",
) -> tuple[str | None, str | None, str | None]:
    """Read naming fields from a web form; blank → None (inherit global)."""

    def _one(key: str, maxlen: int) -> str | None:
        raw = str(form.get(key) or "").strip()[:maxlen]
        return raw or None

    return _one(prefix_key, 64), _one(suffix_key, 64), _one(pattern_key, 255)


async def generate_pg_username(
    session: AsyncSession,
    *,
    user_id: int | None = None,
    buyer_id: int | None = None,
    plan: object | None = None,
    plan_prefix: str | None = None,
    plan_suffix: str | None = None,
    plan_pattern: str | None = None,
    reseller_id: int | None = None,
    user: BotUser | None = None,
    chosen_name: str | None = None,
) -> str:
    """Generate a Pasarguard username using plan overrides when set, else globals.

    ``chosen_name`` (the buyer's validated name) takes the place of ``{random}``.

    ``user_id`` fills ``{id}`` (order id on delivery; bot-user id on manual
    assign).  ``buyer_id`` / ``user`` resolve ``{username}`` — never look up
    ``BotUser`` by the naming ``{id}`` value when ``buyer_id`` is set.
    """
    from app.services.users import get_all_settings

    ui = await get_all_settings(session, reseller_id=reseller_id)
    if plan is not None and plan_prefix is None and plan_suffix is None and plan_pattern is None:
        plan_prefix, plan_suffix, plan_pattern = naming_from_plan(plan)
    prefix, suffix, pattern = resolve_username_naming(
        ui,
        plan_prefix=plan_prefix,
        plan_suffix=plan_suffix,
        plan_pattern=plan_pattern,
    )
    # Prefer explicit buyer PK / preloaded buyer; fall back to user_id only when
    # buyer_id is omitted (manual-assign path where user_id is BotUser.id).
    if user is None and "{username}" in pattern:
        lookup_pk = buyer_id if buyer_id is not None else user_id
        if lookup_pk is not None:
            user = await session.get(BotUser, lookup_pk)
    volume = getattr(plan, "data_limit_gb", None)
    fallback_id = "" if user_id is None else str(user_id)
    tg_fallback = str(getattr(user, "telegram_id", None) or fallback_id)
    return _random_username(
        prefix=prefix,
        suffix=suffix,
        pattern=pattern,
        user_id=user_id,
        username=getattr(user, "username", None) or tg_fallback,
        plan_volume=f"{volume:g}" if volume is not None and volume > 0 else "unlimited",
        chosen_name=chosen_name,
    )


async def list_active_plans(
    session: AsyncSession,
    *,
    include_trial: bool = True,
    reseller_id: int | None = None,
) -> list[Plan]:
    """Active shop catalog.

    On a shop's bot (or when reseller_id is passed) the Owner's plans in that shop's scope,
    at the shop's prices. On the platform bot, the platform's own plans.
    """
    from app.services.users import current_shop_reseller_id

    rid = reseller_id if reseller_id is not None else current_shop_reseller_id()
    q = select(Plan).where(Plan.is_active.is_(True), await sellable_plan_clause(session, rid or None))
    q = q.order_by(Plan.sort_order, Plan.id)
    result = await session.execute(q)
    plans = list(result.scalars().all())
    if not include_trial:
        plans = [p for p in plans if not p.is_trial]
    await annotate_prices(session, plans, shop_id=rid)
    return plans


async def get_plan(session: AsyncSession, plan_id: int) -> Optional[Plan]:
    return await session.get(Plan, plan_id)


async def get_catalog_plan(session: AsyncSession, plan_id: int) -> Optional[Plan]:
    """Plan visible in the current shop bot context (tenant-scoped)."""
    from app.services.users import current_shop_reseller_id

    plan = await session.get(Plan, plan_id)
    if not plan:
        return None
    shop_rid = current_shop_reseller_id()
    if not await is_sellable_plan(session, shop_rid or None, plan):
        return None
    await quote_product(session, plan, shop_id=shop_rid)
    return plan


def is_customer_order_in_current_shop(order: Order | None, user_id: int) -> bool:
    """True when the order is this customer's and was placed in the bot being used.

    A payment button can outlive the bot it was shown in; paying from another
    shop's bot would send the money to that shop's card, gateway or review queue.
    """
    return (
        order is not None
        and int(order.user_id) == int(user_id)
        and int(order.reseller_id or 0) == int(_shop_reseller_id() or 0)
    )


def _shop_reseller_id() -> int | None:
    """Always attribute orders to the current shop bot, never sticky user.reseller_id."""
    from app.services.users import current_shop_reseller_id

    rid = current_shop_reseller_id()
    return int(rid) if rid else None


def _legacy_code_shop(order: Order | None) -> int | None:
    """The shop a legacy ``DiscountCode`` would discount; those codes have no shop and are the platform's."""
    if order is not None:
        return int(order.reseller_id) if order.reseller_id else None
    return _shop_reseller_id()


async def apply_discount(session: AsyncSession, code: str | None, amount: int, *, order: Order | None = None) -> tuple[int, str | None]:
    """Read-only discount preview (does not consume uses)."""
    if not code:
        return 0, None
    normalized = "".join(code.split()).upper()
    gift = (await session.execute(select(ChargeCode).where(ChargeCode.code == normalized))).scalar_one_or_none()
    if gift:
        from app.services.gift_codes import preview_gift_discount

        return await preview_gift_discount(session, gift, amount, order=order, shop_id=_shop_reseller_id())
    if _legacy_code_shop(order) is not None:
        return 0, None
    result = await session.execute(
        select(DiscountCode).where(DiscountCode.code == normalized, DiscountCode.is_active.is_(True))
    )
    row = result.scalar_one_or_none()
    if not row:
        return 0, None
    if row.max_uses is not None and row.used_count >= row.max_uses:
        return 0, None
    discount = int(amount * row.percent / 100)
    return discount, row.code


async def apply_discount_to_order(
    session: AsyncSession,
    order: Order,
    code: str | None,
) -> Order:
    """Reserve a discount code onto a still-payable order (consumes one use)."""
    if await apply_random_discount(session, order, code=code):
        await session.commit()
        await session.refresh(order)
        return order
    # Only before a payment method is locked in — otherwise Payment.amount drifts.
    if order.status not in {
        OrderStatus.PENDING.value,
        OrderStatus.REJECTED.value,
    }:
        raise ValueError("این سفارش قابل تخفیف نیست")
    if order.discount_code:
        raise ValueError("روی این سفارش قبلاً تخفیف اعمال شده")
    normalized = "".join((code or "").split()).upper()
    async with session.begin_nested():
        # Serialize two discount submissions for the same payable order.
        claim = await session.execute(update(Order).where(
            Order.id == order.id, Order.discount_code.is_(None),
            Order.status.in_((OrderStatus.PENDING.value, OrderStatus.REJECTED.value)),
        ).values(amount=Order.amount).execution_options(synchronize_session=False))
        if claim.rowcount != 1:
            raise ValueError("این سفارش قابل تخفیف نیست یا قبلاً تخفیف گرفته است")
        await session.refresh(order)
        base = int(order.amount) + int(order.discount_amount or 0)
        if normalized.startswith("LOY"):
            from app.services.loyalty import reserve_loyalty_discount

            discount, used_code = await reserve_loyalty_discount(
                session, user_id=int(order.user_id), code=normalized,
                order=order, base_amount=base, coupon_cap=base - await order_cost_floor(session, order),
            )
        else:
            discount, used_code = await _reserve_discount_code(session, code, base, order=order)
        if not used_code:
            raise ValueError("کد تخفیف نامعتبر است")
        await replace_rule_with_code(session, int(order.id), discount)
        order.discount_amount = discount
        order.discount_code = used_code
        order.amount = max(0, base - discount)
        await session.flush()
        await record_code_discount(session, order, amount=discount)
    await session.commit()
    await session.refresh(order)
    return order


async def _reserve_discount_code(
    session: AsyncSession, code: str | None, amount: int, *, order: Order | None = None
) -> tuple[int, str | None]:
    """Atomically reserve one use at order creation (prevents max_uses races)."""
    if not code:
        return 0, None
    from sqlalchemy import or_

    normalized = "".join(code.split()).upper()
    gift = (await session.execute(select(ChargeCode).where(ChargeCode.code == normalized))).scalar_one_or_none()
    if gift:
        from app.services.gift_codes import reserve_gift_discount

        if order is None:
            return 0, None
        return await reserve_gift_discount(session, gift, order, amount)
    if _legacy_code_shop(order) is not None:
        return 0, None
    result = await session.execute(
        select(DiscountCode).where(DiscountCode.code == normalized, DiscountCode.is_active.is_(True))
    )
    row = result.scalar_one_or_none()
    if not row:
        return 0, None
    if row.max_uses is not None and row.used_count >= row.max_uses:
        return 0, None
    claim = await session.execute(
        update(DiscountCode)
        .where(
            DiscountCode.id == row.id,
            DiscountCode.is_active.is_(True),
            or_(
                DiscountCode.max_uses.is_(None),
                DiscountCode.used_count < DiscountCode.max_uses,
            ),
        )
        .values(used_count=DiscountCode.used_count + 1)
        .execution_options(synchronize_session=False)
    )
    if claim.rowcount != 1:
        return 0, None
    pct = max(0, min(100, int(row.percent or 0)))
    discount = int(amount * pct / 100)
    return discount, row.code


async def _apply_new_order_discount(
    session: AsyncSession, order: Order, code: str | None, *, automatic: bool = True, cost_floor: int = 0,
) -> None:
    """Freeze one checkout reduction before any payment can be created."""
    try:
        if code and await apply_random_discount(session, order, code=code):
            return
        discount, used_code = await _reserve_discount_code(session, code, int(order.amount), order=order)
        order.amount = max(0, int(order.amount) - discount)
        order.discount_amount = int(order.discount_amount or 0) + discount
        order.discount_code = used_code
        await record_code_discount(session, order, amount=discount)
        await apply_automatic_discounts(session, order, random=automatic, cost_floor=cost_floor)
    except ValueError:
        await session.rollback()
        raise


async def create_order(
    session: AsyncSession,
    *,
    user_id: int,
    plan_id: int,
    reseller_id: int | None = None,
    discount_code: str | None = None,
    trial_phone_hash: str | None = None,
    trial_telegram_id: int | None = None,
    expected_price: int | None = None,
    apply_automatic_discount: bool = True,
) -> Order:
    plan = await get_catalog_plan(session, plan_id)
    if not plan or not plan.is_active:
        raise ValueError("پلن یافت نشد")
    assert_expected_price(displayed_quote(plan), expected_price)
    shop_rid = _shop_reseller_id()
    # Ignore sticky attribution from caller — shop bot context wins.
    _ = reseller_id
    cost_floor = 0
    if shop_rid:
        cost_floor = await precheck_shop_sale(session, shop_rid, await new_order_subject(session, shop_rid, plan))
    if not plan.is_trial:
        await require_purchase_contact(session, user_id)
    if plan.is_trial:
        # One free trial per user per shop — unique claim closes the race window.
        shop_key = str(int(shop_rid)) if shop_rid is not None else "platform"
        from app.services.users import get_all_settings, on

        ui = await get_all_settings(session, reseller_id=shop_rid)
        phone_hash = (trial_phone_hash or "").strip() or None
        tg_id = int(trial_telegram_id) if trial_telegram_id else None
        if on(ui.get("trial_require_contact")) and not phone_hash:
            raise ValueError("برای دریافت تست باید شماره تماس خود را تأیید کنید")
        if on(ui.get("trial_require_iran_phone")) and not phone_hash:
            raise ValueError("برای دریافت تست باید شماره موبایل ایران را تأیید کنید")
        # Before the claim: a refused young account must not burn its one trial.
        await assert_trial_account_age(session, user_id, settings=ui)
        claim = TrialClaim(
            user_id=user_id,
            shop_key=shop_key,
            phone_hash=phone_hash,
            telegram_id=tg_id,
        )
        try:
            async with session.begin_nested():
                session.add(claim)
                await session.flush()
        except IntegrityError as exc:
            raise ValueError("پلن تست رایگان را قبلاً دریافت کرده‌اید") from exc
    order = Order(
        user_id=user_id,
        plan_id=plan.id,
        reseller_id=shop_rid,
        amount=sale_price(plan),
        discount_amount=0,
        status=OrderStatus.PENDING.value,
    )
    session.add(order)
    await session.flush()
    await ensure_member(session, user_id, shop_rid)
    await _apply_new_order_discount(
        session, order, discount_code, automatic=apply_automatic_discount, cost_floor=cost_floor,
    )
    if plan.is_trial:
        shop_key = str(int(shop_rid)) if shop_rid is not None else "platform"
        row = (
            await session.execute(
                select(TrialClaim).where(
                    TrialClaim.user_id == user_id,
                    TrialClaim.shop_key == shop_key,
                )
            )
        ).scalar_one_or_none()
        if row is not None:
            row.order_id = order.id
    await session.commit()
    await session.refresh(order)
    return order


def calc_custom_plan_price(
    *,
    gb: float | int,
    days: int,
    price_per_gb: int,
    price_per_day: int,
) -> int:
    # Ceil fractional GB so e.g. 1.9 is billed as 2 (never undercharge).
    gb_units = max(0, math.ceil(float(gb))) if float(gb) > 0 else 0
    return max(0, gb_units * int(price_per_gb) + int(days) * int(price_per_day))


CUSTOM_ORDER_NOTE = "custom"
CUSTOM_PLAN_UNCONFIGURED = "پلن دلخواه فعلاً در دسترس نیست؛ لطفاً یکی از پلن‌های آماده را انتخاب کنید"


async def create_custom_order(
    session: AsyncSession,
    *,
    user_id: int,
    data_limit_gb: float,
    duration_days: int,
    reseller_id: int | None = None,
    discount_code: str | None = None,
) -> Order:
    """Create an order for a user-chosen GB/days combo via an inactive temp Plan (platform only).

    A shop sells only the Owner's plans, so a shop has no custom plan.
    """
    if _shop_reseller_id():
        raise ValueError(CUSTOM_NOT_SOLD_IN_SHOPS)
    await require_purchase_contact(session, user_id)
    from app.services.users import get_all_settings, on

    ui = await get_all_settings(session)
    if not on(ui.get("custom_plan_enabled")):
        raise ValueError("پلن دلخواه فعال نیست")
    # Require at least one active catalog plan (non-trial)
    catalog = await list_active_plans(session, include_trial=False)
    if not catalog:
        raise ValueError("پلن دلخواه بدون پلن فعال در فروشگاه در دسترس نیست")

    min_gb = int(float(ui.get("custom_plan_min_gb") or 1))
    max_gb = int(float(ui.get("custom_plan_max_gb") or 500))
    min_days = int(float(ui.get("custom_plan_min_days") or 1))
    max_days = int(float(ui.get("custom_plan_max_days") or 365))
    price_per_gb = int(float(ui.get("custom_plan_price_per_gb") or 1000))
    price_per_day = int(float(ui.get("custom_plan_price_per_day") or 500))

    gb = float(data_limit_gb)
    days = int(duration_days)
    if gb < min_gb or gb > max_gb:
        raise ValueError(f"حجم باید بین {min_gb} تا {max_gb} گیگابایت باشد")
    if days < min_days or days > max_days:
        raise ValueError(f"مدت باید بین {min_days} تا {max_days} روز باشد")

    amount = calc_custom_plan_price(
        gb=gb,
        days=days,
        price_per_gb=price_per_gb,
        price_per_day=price_per_day,
    )
    tpl_raw = (ui.get("custom_plan_template_id") or "").strip()
    tpl_id = int(tpl_raw) if tpl_raw.isdigit() else None
    group_ids = (ui.get("custom_plan_group_ids") or "").strip() or None
    name_prefix = (ui.get("custom_plan_username_prefix") or "").strip() or None
    name_suffix = (ui.get("custom_plan_username_suffix") or "").strip() or None
    name_pattern = (ui.get("custom_plan_username_pattern") or "").strip() or None
    _ = reseller_id  # sticky user attribution must not override shop context
    if not tpl_id and not parse_group_ids(group_ids):
        # Delivery needs a template or groups; refuse before payment, not after it.
        raise ValueError(CUSTOM_PLAN_UNCONFIGURED)

    plan = Plan(
        name="پلن دلخواه",
        description=f"سفارشی {gb:g} گیگابایت / {days} روز",
        price=amount,
        duration_days=days,
        data_limit_gb=gb,
        pg_template_id=tpl_id,
        pg_group_ids=group_ids,
        pg_username_prefix=name_prefix,
        pg_username_suffix=name_suffix,
        pg_username_pattern=name_pattern,
        is_active=False,
        is_trial=False,
        sort_order=9999,
    )
    session.add(plan)
    await session.flush()

    amount = quote_price(PriceTarget(amount, kind="custom"), await active_discounts(session, shop_id=None)).price
    order = Order(
        user_id=user_id,
        plan_id=plan.id,
        reseller_id=None,
        amount=amount,
        discount_amount=0,
        status=OrderStatus.PENDING.value,
        note=CUSTOM_ORDER_NOTE,
    )
    session.add(order)
    await session.flush()
    await ensure_member(session, user_id, None)
    await _apply_new_order_discount(session, order, discount_code)
    await session.commit()
    await session.refresh(order)
    return order


def parse_wholesale_tiers(raw: str | None) -> list[dict]:
    """Parse wholesale discount tiers from settings JSON.

    Expected shape: [{"min":5,"percent":10},{"min":20,"percent":20}]
    Invalid entries are skipped. Sorted by min ascending.
    """
    import json

    text = (raw or "").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    tiers: list[dict] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        try:
            mn = int(item.get("min"))
            pct = int(item.get("percent"))
        except (TypeError, ValueError):
            continue
        if mn < 1 or pct < 0 or pct > 100:
            continue
        tiers.append({"min": mn, "percent": pct})
    tiers.sort(key=lambda t: t["min"])
    return tiers


def wholesale_bounds(ui: dict | None) -> tuple[int, int]:
    ui = ui or {}
    try:
        mn = int(float(ui.get("wholesale_min_qty") or 5))
    except (TypeError, ValueError):
        mn = 5
    try:
        mx = int(float(ui.get("wholesale_max_qty") or 20))
    except (TypeError, ValueError):
        mx = 20
    mn = max(1, mn)
    mx = max(mn, mx)
    return mn, mx


def wholesale_tier_percent(qty: int, tiers: list[dict]) -> int:
    best = 0
    for t in tiers:
        if int(qty) >= int(t["min"]):
            best = int(t["percent"])
    return best


def calc_wholesale_price(*, unit_price: int, quantity: int, percent: int) -> tuple[int, int]:
    """Return (payable_amount, discount_amount) for wholesale qty."""
    gross = max(0, int(unit_price)) * max(1, int(quantity))
    pct = max(0, min(100, int(percent)))
    discount = int(gross * pct / 100)
    return max(0, gross - discount), discount


def wholesale_description(ui: dict | None) -> str:
    """Persian help text shown in the bot wholesale flow."""
    ui = ui or {}
    mn, mx = wholesale_bounds(ui)
    tiers = parse_wholesale_tiers(ui.get("wholesale_tiers"))
    lines = [
        f"حداقل خرید: <b>{mn}</b> عدد",
        f"حداکثر خرید: <b>{mx}</b> عدد",
    ]
    if tiers:
        lines.append("")
        lines.append("تخفیف پلکانی:")
        for t in tiers:
            lines.append(
                f"• خرید از <b>{t['min']}</b> عدد به بالا → <b>{t['percent']}٪</b> تخفیف"
            )
    else:
        lines.append("")
        lines.append("در حال حاضر تخفیف پلکانی تعریف نشده است.")
    return "\n".join(lines)


def plan_limit_bytes(plan: Plan) -> int:
    """Per-user limit of a non-template plan in bytes; 0 is unlimited (same rounding as delivery)."""
    return int(plan.data_limit_gb * (1024**3)) if plan.data_limit_gb is not None else 0


# Order.renewal_snapshot kind holding the panel usernames of a new purchase, by item index.
CREATE_SNAPSHOT_KIND = "create"
SAVED_NAME_TAKEN = "نام ذخیره‌شدهٔ این سفارش در پنل متعلق به کاربر دیگری است؛ تحویل نیاز به بررسی پشتیبانی دارد"


def _saved_create_usernames(order: Order) -> dict[int, str]:
    """Usernames an earlier delivery attempt of this order chose before calling the panel."""
    raw = getattr(order, "renewal_snapshot", None)
    if not isinstance(raw, str) or not raw:
        return {}
    try:
        snapshot = json.loads(raw)
    except ValueError:
        return {}
    if not isinstance(snapshot, dict) or snapshot.get("kind") != CREATE_SNAPSHOT_KIND:
        return {}
    names = snapshot.get("usernames")
    if not isinstance(names, dict):
        return {}
    return {int(k): str(v) for k, v in names.items() if str(k).isdigit() and isinstance(v, str) and v}


def _is_custom_order(order: Order) -> bool:
    return _order_note(order) == CUSTOM_ORDER_NOTE


async def _reserve_shop_delivery(session: AsyncSession, order: Order, plan: Plan, *, quantity: int) -> int | None:
    """Debit a shop order's cost before its panel calls; None for a platform order."""
    return await reserve_for_delivery(
        session, order,
        lambda shop_id: new_order_subject(
            session, shop_id, plan, quantity=quantity, is_custom=_is_custom_order(order)
        ),
    )


def order_quantity(order: Order) -> int:
    qty = getattr(order, "quantity", None)
    n: int | None
    try:
        n = int(qty) if qty is not None else None
    except (TypeError, ValueError):
        n = None
    if n is None or n < 1:
        note = (order.note or "").strip()
        if note.startswith("wholesale:"):
            try:
                n = int(note.split(":", 1)[1])
            except (TypeError, ValueError):
                n = 1
        else:
            n = 1
    return max(1, n)


async def create_wholesale_order(
    session: AsyncSession,
    *,
    user_id: int,
    plan_id: int,
    quantity: int,
    reseller_id: int | None = None,
) -> Order:
    """Create a bulk order for N identical services of one catalog plan."""
    await require_purchase_contact(session, user_id)
    from app.services.users import get_all_settings, on

    ui = await get_all_settings(session)
    if not on(ui.get("wholesale_enabled")):
        raise ValueError("فروش عمده فعال نیست")
    plan = await get_catalog_plan(session, plan_id)
    if not plan or not plan.is_active or plan.is_trial:
        raise ValueError("پلن برای فروش عمده در دسترس نیست")

    mn, mx = wholesale_bounds(ui)
    qty = int(quantity)
    if qty < mn or qty > mx:
        raise ValueError(f"تعداد باید بین {mn} تا {mx} باشد")

    tiers = parse_wholesale_tiers(ui.get("wholesale_tiers"))
    pct = wholesale_tier_percent(qty, tiers)
    amount, discount = calc_wholesale_price(
        unit_price=sale_price(plan), quantity=qty, percent=pct
    )
    shop_rid = _shop_reseller_id()
    _ = reseller_id
    if shop_rid:
        await precheck_shop_sale(session, shop_rid, await new_order_subject(session, shop_rid, plan, quantity=qty))
    order = Order(
        user_id=user_id,
        plan_id=plan.id,
        reseller_id=shop_rid,
        amount=amount,
        discount_amount=discount,
        discount_code=f"wholesale:{pct}%" if pct else None,
        quantity=qty,
        status=OrderStatus.PENDING.value,
        note=f"wholesale:{qty}",
    )
    session.add(order)
    await ensure_member(session, user_id, shop_rid)
    await session.flush()
    await record_code_discount(session, order, amount=discount)
    await apply_random_discount(session, order)
    await session.commit()
    await session.refresh(order)
    return order


_PAYABLE_ORDER_STATUSES = frozenset(
    {
        OrderStatus.PENDING.value,
        OrderStatus.REJECTED.value,
        OrderStatus.AWAITING_RECEIPT.value,
    }
)


async def _claim_payable_order(
    session: AsyncSession,
    order: Order,
    *,
    payment_method: str,
) -> Order:
    """Atomically claim a payable order → PAID. Prevents double wallet/free pay."""
    if order.status == OrderStatus.DELIVERED.value:
        return order
    order_id = int(order.id)
    with session.no_autoflush:
        claim = await session.execute(
            update(Order)
            .where(
                Order.id == order_id,
                Order.status.in_(tuple(_PAYABLE_ORDER_STATUSES)),
            )
            .values(status=OrderStatus.PAID.value, payment_method=payment_method)
            .execution_options(synchronize_session=False)
        )
    if claim.rowcount != 1:
        fresh = await session.get(Order, order_id)
        if fresh and fresh.status == OrderStatus.DELIVERED.value:
            return fresh
        raise ValueError("این سفارش قابل پرداخت نیست")
    await session.refresh(order)
    return order


async def manual_fulfill_unpaid_order(
    session: AsyncSession,
    order: Order,
    *,
    note: str = "web manual approve",
) -> tuple[Order, Payment]:
    """Staff override: mark an unpaid order paid and deliver without a receipt.

    Used when status is pending / awaiting_receipt (no pending payment row).
    Still respects single-delivery guards (service_id / delivered).
    """
    note_txt = _order_note(order)
    is_mutation = is_mutation_order_note(note_txt)
    if order.status == OrderStatus.DELIVERED.value:
        raise ValueError("این سفارش قبلاً تحویل شده")
    if order.service_id and not is_mutation:
        raise ValueError("این سفارش قبلاً تحویل شده")
    if order.status not in _PAYABLE_ORDER_STATUSES:
        raise ValueError("این سفارش قابل تأیید نیست")

    method = (order.payment_method or PaymentMethod.CARD.value).strip() or PaymentMethod.CARD.value
    order = await _claim_payable_order(session, order, payment_method=method)
    if order.status == OrderStatus.DELIVERED.value:
        # Concurrent path already finished
        pay = (
            await session.execute(
                select(Payment)
                .where(Payment.order_id == order.id)
                .order_by(Payment.id.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if pay is None:
            raise ValueError("این سفارش قبلاً تحویل شده")
        return order, pay

    payment = Payment(
        order_id=order.id,
        user_id=order.user_id,
        amount=order.amount,
        method=method,
        status=PaymentStatus.APPROVED.value,
        review_note=(note or "").strip() or "web manual approve",
    )
    session.add(payment)
    await session.commit()
    await session.refresh(order)
    await session.refresh(payment)

    if note_txt.startswith("renew:"):
        if not (order.service_id and order.plan_id):
            raise ValueError("سفارش تمدید ناقص است")
        service = await session.get(UserService, order.service_id)
        plan = await session.get(Plan, order.plan_id)
        if not service or not plan:
            raise ValueError("سرویس یا پلن تمدید یافت نشد")
        delivered = await apply_renewal(session, order, service, plan)
        return delivered, payment
    if is_addon_order_note(note_txt):
        from app.services.service_addons import apply_service_addon

        delivered = await apply_service_addon(session, order)
        return delivered, payment
    delivered = await deliver_order(session, order)
    return delivered, payment


def wallet_purchase_reason(order: Order) -> str:
    """Human-readable wallet debit reason (shows wholesale clearly in تراکنش‌ها)."""
    qty = order_quantity(order)
    note = (order.note or "").strip()
    if note.startswith("wholesale:") or qty > 1:
        return f"خرید عمده #{order.id} ({qty} سرویس)"
    if note.startswith("renew:"):
        return f"تمدید سرویس #{order.id}"
    if note.startswith("svc_addon:"):
        return f"افزونه سرویس #{order.id}"
    return f"خرید سفارش #{order.id}"


async def _resume_paid_wallet_order(
    session: AsyncSession, order: Order, user, *, attempt: DeliveryAttempt | None = None
) -> Order:
    """Continue delivery for a PAID wallet order (first attempt or crash recovery)."""
    _ = user
    return await fulfill_paid_order(session, order, attempt=attempt)


async def _require_checkout_contact(session: AsyncSession, order: Order) -> None:
    if is_mutation_order_note(order.note) or order.plan_id is None:
        return
    if not await purchase_contact_needed(session, order.user_id, shop_key=order.reseller_id or 0):
        return
    is_trial = await session.scalar(select(Plan.is_trial).where(Plan.id == order.plan_id))
    if not is_trial:
        raise ValueError(CONTACT_REQUIRED_MESSAGE)


async def _resume_unfinished_wallet_order(session: AsyncSession, order: Order, user) -> Order | None:
    """Crash recovery: PAID wallet order with an approved payment whose delivery never finished.

    Returns None when the order is not in that state. Refuses to deliver again when an
    earlier attempt left the panel outcome unknown; staff decide that case.
    """
    if not (
        order.status == OrderStatus.PAID.value
        and (order.payment_method or "") == PaymentMethod.WALLET.value
    ):
        return None
    existing = (
        await session.execute(
            select(Payment)
            .where(
                Payment.order_id == order.id,
                Payment.method == PaymentMethod.WALLET.value,
                Payment.status == PaymentStatus.APPROVED.value,
            )
            .order_by(Payment.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if existing is None:
        return None
    if existing.review_note == UNKNOWN_DELIVERY_NOTE:
        # The panel may already hold this buyer's account; staff decide, not a re-tap.
        raise DeliveryOutcomeUnknown()
    resumed = await _resume_paid_wallet_order(session, order, user)
    if resumed.status == OrderStatus.DELIVERED.value:
        # Local import: ux20 imports this module.
        from app.services.ux20 import resolve_delivery_failure

        await resolve_delivery_failure(session, int(resumed.id))
        await session.commit()
    return resumed


@outside_web_read_budget
async def pay_with_wallet(session: AsyncSession, order: Order, user) -> Order:
    if order.status == OrderStatus.DELIVERED.value:
        return order
    # Fail-closed: never debit one user for another user's order
    try:
        oid_user = int(order.user_id)
        payer = int(getattr(user, "id", 0) or 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("سفارش متعلق به این کاربر نیست") from exc
    if payer <= 0 or oid_user != payer:
        raise ValueError("سفارش متعلق به این کاربر نیست")

    resumed = await _resume_unfinished_wallet_order(session, order, user)
    if resumed is not None:
        return resumed

    if order.status not in _PAYABLE_ORDER_STATUSES:
        raise ValueError("این سفارش قابل پرداخت با کیف پول نیست")
    await _require_checkout_contact(session, order)

    payment: Payment | None = None
    debited = False
    order = await _claim_payable_order(
        session, order, payment_method=PaymentMethod.WALLET.value
    )
    if order.status == OrderStatus.DELIVERED.value:
        return order
    try:
        # Single DB transaction for claim + debit + payment row (commit=False debit).
        # Prevents: wallet drained / order PAID / no payment row after a mid-flow crash.
        shop_id = int(order.reseller_id) if order.reseller_id else None
        if order.amount > 0:
            await debit_wallet(
                session,
                user,
                order.amount,
                wallet_purchase_reason(order),
                shop_id=shop_id,
                commit=False,
            )
            debited = True
        payment = Payment(
            order_id=order.id,
            user_id=user.id,
            amount=order.amount,
            method=PaymentMethod.WALLET.value,
            status=PaymentStatus.APPROVED.value,
            wallet_shop_id=shop_id,
        )
        session.add(payment)
        await session.commit()
        await session.refresh(order)
        await session.refresh(payment)
    except Exception:
        await _undo_uncommitted_wallet_payment(session, order, user, debited=debited)
        raise
    # Local import: service_renewals imports this module.
    from app.services.service_renewals import RenewalPendingReview

    attempt = DeliveryAttempt()
    try:
        return await _resume_paid_wallet_order(session, order, user, attempt=attempt)
    except RenewalPendingReview as exc:
        # A lost panel response is not evidence that the paid renewal failed: keep the money,
        # list the order for the retry job (it re-sends the saved target) and for staff.
        await hold_unknown_delivery_for_review(session, order, error=str(exc))
        raise
    except (AddonPendingReview, ShopChargePending):
        # An add-on's outcome is for staff; a shop that cannot pay yet keeps the paid order for
        # a retry after its top-up (nothing reached the panel).
        raise
    except Exception as exc:
        if not await _wallet_delivery_may_hold(session, order, user, payment=payment, attempt=attempt):
            await _refund_failed_wallet_delivery(session, order, user, payment=payment)
            raise
        if order.status == OrderStatus.DELIVERED.value:
            return order
        # The panel may have created the account: refunding now would sell it for free.
        raise await hold_unknown_delivery_for_review(session, order, error=str(exc)) from exc


async def _undo_uncommitted_wallet_payment(
    session: AsyncSession, order: Order, user, *, debited: bool
) -> None:
    """The claim, debit and payment row did not commit: put the order back as payable."""
    if getattr(order, "renewal_snapshot", None):
        await session.refresh(order)
        await session.refresh(user)
    # Only refund when we actually debited — never mint balance on debit failure.
    if debited and order.amount > 0:
        shop_id = int(order.reseller_id) if order.reseller_id else None
        await credit_wallet(
            session,
            user,
            order.amount,
            f"برگشت خرید ناموفق #{order.id}",
            shop_id=shop_id,
        )
    order.status = OrderStatus.PENDING.value
    await session.commit()


async def _wallet_delivery_may_hold(
    session: AsyncSession,
    order: Order,
    user,
    *,
    payment: Payment,
    attempt: DeliveryAttempt,
) -> bool:
    """True when a failed delivery may have reached the panel, so the payment must stay.

    A new purchase whose create call got no answer stays paid and is held for staff;
    refunding it would let the buyer keep a panel user they did not pay for.
    """
    if not session.is_active:
        await rollback_quiet(session)
    await session.refresh(order)
    await session.refresh(user)
    await session.refresh(payment)
    if order.status != OrderStatus.PAID.value or order.service_mutation_pending:
        # Sealed as delivered, or still claimed: the panel holds the change.
        logger.warning("wallet order %s kept after delivery error status=%s", order.id, order.status, exc_info=True)
        return True
    return attempt.panel_may_hold_account


async def _refund_failed_wallet_delivery(
    session: AsyncSession, order: Order, user, *, payment: Payment
) -> None:
    """The panel definitely holds nothing for this order: return the money and reopen it."""
    if order.amount > 0:
        shop_id = int(order.reseller_id) if order.reseller_id else None
        await credit_wallet(
            session,
            user,
            order.amount,
            f"برگشت خرید ناموفق #{order.id}",
            shop_id=shop_id,
        )
    order.status = OrderStatus.PENDING.value
    payment.status = PaymentStatus.REJECTED.value
    payment.review_note = payment.review_note or "delivery_failed_refunded"
    await session.commit()


async def mark_order_free_paid(session: AsyncSession, order: Order, user_id: int) -> Order:
    """Mark a zero-amount order as paid with an approved payment row."""
    if order.amount > 0:
        raise ValueError("فقط سفارش رایگان قابل علامت‌گذاری رایگان است")
    if order.status == OrderStatus.DELIVERED.value:
        return order
    await _require_checkout_contact(session, order)
    order = await _claim_payable_order(
        session, order, payment_method=PaymentMethod.WALLET.value
    )
    if order.status == OrderStatus.DELIVERED.value:
        return order
    session.add(
        Payment(
            order_id=order.id,
            user_id=user_id,
            amount=0,
            method=PaymentMethod.WALLET.value,
            status=PaymentStatus.APPROVED.value,
        )
    )
    await session.commit()
    await session.refresh(order)
    return order


@dataclass(slots=True)
class DeliveryAttempt:
    """What a failed ``deliver_order`` may have left on the panel."""

    panel_may_hold_account: bool = False


UNKNOWN_DELIVERY_NOTE = "delivery_outcome_unknown"


class DeliveryOutcomeUnknown(ValueError):
    """A paid delivery failed after the panel may have created the account."""

    def __init__(self) -> None:
        super().__init__(
            "پرداخت شما ثبت شد اما نتیجه تحویل سرویس نیاز به بررسی پشتیبانی دارد. "
            "دوباره خرید نکنید."
        )


async def hold_unknown_delivery_for_review(
    session: AsyncSession, order: Order, *, error: str
) -> DeliveryOutcomeUnknown:
    """Keep the paid order for staff after an unknown panel outcome; never refund or retry.

    The approved payment is stamped so automatic re-entry (a buyer tapping pay again)
    is refused, and the order is listed under failed deliveries for a staff decision.
    """
    payment = await session.scalar(
        select(Payment)
        .where(Payment.order_id == int(order.id), Payment.status == PaymentStatus.APPROVED.value)
        .order_by(Payment.id.desc())
        .limit(1)
    )
    # The stamp stops a second account. A renewal re-sends its saved absolute target instead,
    # so a retry (a buyer's re-tap or the retry job) stays allowed.
    if payment is not None and not _order_note(order).startswith("renew:"):
        payment.review_note = UNKNOWN_DELIVERY_NOTE
        await session.commit()
    # Local import: ux20 imports this module.
    from app.services.ux20 import note_delivery_send_failure

    await note_delivery_send_failure(session, order=order, payment=payment, error=error)
    return DeliveryOutcomeUnknown()


def is_unsent_panel_request(exc: BaseException) -> bool:
    """True when the panel never received the request (no connection), so nothing was created."""
    return isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout))


async def settle_failed_free_delivery(
    session: AsyncSession,
    order: Order,
    *,
    attempt: DeliveryAttempt,
    error: str,
    reopen: bool = True,
) -> Payment | None:
    """After a free order's delivery failed: revert it for a retry, or keep it for staff.

    When the panel may already hold the account (no answer to the create call), a retry
    would mint another one, so the order stays paid, its trial claim stays spent, and it is
    listed under failed deliveries. Returns its approved payment for the staff notice then;
    None when the order was reverted and the buyer may try again.
    """
    if not attempt.panel_may_hold_account:
        await revert_failed_free_delivery(session, order, reopen=reopen)
        return None
    payment = await session.scalar(
        select(Payment)
        .where(Payment.order_id == int(order.id), Payment.status == PaymentStatus.APPROVED.value)
        .order_by(Payment.id.desc())
        .limit(1)
    )
    # Local import: ux20 imports this module.
    from app.services.ux20 import note_delivery_send_failure

    await note_delivery_send_failure(session, order=order, payment=payment, error=error)
    return payment


async def revert_failed_free_delivery(
    session: AsyncSession, order: Order, *, reopen: bool = True
) -> None:
    """Undo a free claim after a delivery failure.

    ``reopen`` puts the order back to pending so the buyer can retry; otherwise it is
    cancelled (a staff free order keeps a zero amount and must not be paid later).
    """
    if getattr(order, "service_mutation_pending", False):
        return
    order.status = OrderStatus.PENDING.value if reopen else OrderStatus.CANCELLED.value
    pays = await session.execute(
        select(Payment).where(
            Payment.order_id == order.id,
            Payment.status == PaymentStatus.APPROVED.value,
        )
    )
    for p in pays.scalars().all():
        p.status = PaymentStatus.REJECTED.value
        p.review_note = p.review_note or "delivery_failed"
    # Release trial + reserved discount so a failed first attempt does not burn them
    await _release_trial_claim_for_order(session, order)
    await _release_order_discount(session, order)
    await session.commit()


async def _release_discount_code(session: AsyncSession, code: str | None, *, order: Order | None = None) -> None:
    """Best-effort decrement of a previously reserved discount use."""
    if order is not None and order.random_discount_id is not None:
        return
    if not code:
        return
    if order is not None:
        from app.services.gift_codes import release_gift_discount

        if await release_gift_discount(session, order):
            return
    normalized = code.upper().strip()
    if normalized.startswith("LOY"):
        # Loyalty path needs the order context — handled by release_loyalty_discount_for_order
        return
    await session.execute(
        update(DiscountCode)
        .where(
            DiscountCode.code == normalized,
            DiscountCode.used_count > 0,
        )
        .values(used_count=DiscountCode.used_count - 1)
        .execution_options(synchronize_session=False)
    )


async def _release_reserved_discount(session: AsyncSession, order: Order) -> None:
    """Give back the code or loyalty entitlement an unpaid order holds and release its ledger lines.

    The order's amounts are left alone; nothing is committed.
    """
    if order.discount_code:
        if str(order.discount_code).upper().startswith("LOY"):
            from app.services.loyalty import release_loyalty_discount_for_order

            await release_loyalty_discount_for_order(session, order)
        else:
            await _release_discount_code(session, order.discount_code, order=order)
    await release_rule_discount(session, int(order.id))
    await release_order_discounts(session, int(order.id))


async def _release_order_discount(session: AsyncSession, order: Order) -> None:
    """Undo the code reduction of an order that stays payable (a rejected or failed attempt).

    A random draw is kept: its amount is reserved for this order until the window ends.
    """
    if order.random_discount_id is not None:
        return
    if not order.discount_code:
        return
    await _release_reserved_discount(session, order)
    order.amount = int(order.amount) + int(order.discount_amount or 0)
    order.discount_amount = 0
    order.discount_code = None


def _trial_shop_key_for_order(order: Order) -> str:
    """Canonical TrialClaim.shop_key — must match create_order ('platform' / str(rid))."""
    return str(int(order.reseller_id)) if order.reseller_id is not None else "platform"


async def _release_trial_claim_for_order(session: AsyncSession, order: Order) -> None:
    """Drop unpaid trial claim so the user can retry after cancel/reject/stale cleanup."""
    claim = (
        await session.execute(
            select(TrialClaim).where(TrialClaim.order_id == int(order.id))
        )
    ).scalar_one_or_none()
    if claim is None:
        shop_key = _trial_shop_key_for_order(order)
        claim = (
            await session.execute(
                select(TrialClaim).where(
                    TrialClaim.user_id == order.user_id,
                    TrialClaim.shop_key == shop_key,
                )
            )
        ).scalar_one_or_none()
        # Only release unlinked or matching claims — never burn another order's claim.
        if claim is not None and claim.order_id is not None and int(claim.order_id) != int(order.id):
            return
    if claim is not None:
        await session.delete(claim)


async def start_card_payment(session: AsyncSession, order: Order, user_id: int) -> Payment:
    return await start_method_payment(session, order, user_id, PaymentMethod.CARD.value)


async def start_method_payment(
    session: AsyncSession,
    order: Order,
    user_id: int,
    method: str,
) -> Payment:
    """Atomically claim a payable order → AWAITING_RECEIPT (blocks wallet race)."""
    await _require_checkout_contact(session, order)
    order_id = int(order.id)
    with session.no_autoflush:
        claim = await session.execute(
            update(Order)
            .where(
                Order.id == order_id,
                Order.status.in_(tuple(_PAYABLE_ORDER_STATUSES)),
            )
            .values(
                status=OrderStatus.AWAITING_RECEIPT.value,
                payment_method=method,
            )
            .execution_options(synchronize_session=False)
        )
    if claim.rowcount != 1:
        raise ValueError("این سفارش قابل پرداخت نیست")
    pending = list(
        (
            await session.execute(
                select(Payment).where(
                    Payment.order_id == order_id,
                    Payment.status == PaymentStatus.PENDING.value,
                )
            )
        ).scalars().all()
    )
    checkouts = await open_psp_checkouts(session, [int(p.id) for p in pending])
    if method == PaymentMethod.PSP.value:
        reused = reusable_psp_payment(
            pending, checkouts, amount=int(order.amount), now=datetime.now(timezone.utc)
        )
        if reused is not None:
            await session.commit()
            await session.refresh(reused)
            await session.refresh(order)
            return reused
    # Drop older pending payments when switching method, except gateway payments
    # whose link may still be paid; approve_payment supersedes them if another wins.
    for prev in pending:
        if int(prev.id) in checkouts:
            continue
        prev.status = PaymentStatus.REJECTED.value
        prev.review_note = prev.review_note or "replaced by new payment method"
    payment = Payment(
        order_id=order_id,
        user_id=user_id,
        amount=order.amount,
        method=method,
        status=PaymentStatus.PENDING.value,
    )
    session.add(payment)
    await session.commit()
    await session.refresh(payment)
    await session.refresh(order)
    return payment


def stars_amount_for_toman(amount_toman: int, toman_per_star: int) -> int:
    rate = max(1, int(toman_per_star or 1))
    return max(1, (int(amount_toman) + rate - 1) // rate)


async def release_unpaid_order_holds(session: AsyncSession, order: Order) -> None:
    """Give back what an unpaid order held once it was claimed as cancelled; nothing is committed.

    The discount or loyalty code, the trial claim and an unsold custom plan. Call it only after the caller's own atomic claim moved the order to cancelled,
    so two runs never release twice.
    """
    await _release_reserved_discount(session, order)
    # Always attempt trial release (create_order never sets note="trial:…").
    await _release_trial_claim_for_order(session, order)
    await discard_unsold_custom_plan(session, order)


async def attach_receipt(
    session: AsyncSession, payment: Payment, file_id: str, *, first_only: bool = False
) -> Payment:
    """Attach receipt only while payment is still pending (never overwrite approved/rejected).

    ``first_only`` refuses a payment that already has a receipt, so two concurrent
    uploads cannot both reach the reviewers.
    """
    payment_id = int(payment.id)
    conditions = [Payment.id == payment_id, Payment.status == PaymentStatus.PENDING.value]
    if first_only:
        conditions.append(Payment.receipt_file_id.is_(None))
    with session.no_autoflush:
        claim = await session.execute(
            update(Payment)
            .where(*conditions)
            .values(
                receipt_file_id=file_id,
                status=PaymentStatus.PENDING.value,
                receipt_at=datetime.now(timezone.utc),
            )
            .execution_options(synchronize_session=False)
        )
    if claim.rowcount != 1:
        raise ValueError("این پرداخت قابل بروزرسانی نیست")
    if payment.order_id:
        await session.execute(
            update(Order)
            .where(
                Order.id == payment.order_id,
                Order.status.in_(
                    [
                        OrderStatus.PENDING.value,
                        OrderStatus.AWAITING_RECEIPT.value,
                        OrderStatus.AWAITING_APPROVAL.value,
                    ]
                ),
            )
            .values(status=OrderStatus.AWAITING_APPROVAL.value)
            .execution_options(synchronize_session=False)
        )
    await session.commit()
    await session.refresh(payment)
    if payment.order_id:
        order = await session.get(Order, payment.order_id)
        if order is not None and not is_mutation_order_note(_order_note(order)):
            await record_order_funnel(session, order, STEP_RECEIPT, key=f"receipt:payment:{payment_id}")
    return payment


def _wallet_topup_credit_reason(payment_id: int) -> str:
    return f"شارژ کیف پول #{int(payment_id)}"


def _wallet_topup_idempotency_key(payment_id: int) -> str:
    """Ledger key that makes a second credit for the same top-up payment a no-op."""
    return f"topup:payment:{int(payment_id)}"


async def _wallet_topup_already_credited(
    session: AsyncSession, payment: Payment
) -> bool:
    """True when the idempotent top-up ledger row for this payment exists."""
    reason = _wallet_topup_credit_reason(int(payment.id))
    topup_shop = (
        int(payment.wallet_shop_id)
        if getattr(payment, "wallet_shop_id", None)
        else None
    )
    q = select(WalletTransaction.id).where(
        WalletTransaction.user_id == int(payment.user_id),
        WalletTransaction.reason == reason,
        WalletTransaction.amount == int(payment.amount),
    )
    if topup_shop is None:
        q = q.where(WalletTransaction.reseller_id.is_(None))
    else:
        q = q.where(WalletTransaction.reseller_id == topup_shop)
    row = (
        await session.execute(q.limit(1))
    ).scalar_one_or_none()
    return row is not None


# A delivery claim this old is a crashed attempt, never one still waiting on the panel.
DELIVERY_CLAIM_STALE_AFTER = timedelta(minutes=10)
DELIVERY_IN_PROGRESS = "این سفارش همین حالا در حال تحویل است؛ چند دقیقه بعد دوباره تلاش کنید"


async def release_stale_delivery_claim(session: AsyncSession, order: Order) -> None:
    """Return a DELIVERING order to PAID for a retry, only once its claim is old enough.

    Resetting a fresh claim would run a second delivery beside the one in progress and
    create a second panel user (or add a pack twice).
    """
    cutoff = datetime.now(timezone.utc) - DELIVERY_CLAIM_STALE_AFTER
    with session.no_autoflush:
        result = await session.execute(
            update(Order)
            .where(
                Order.id == int(order.id),
                Order.status == OrderStatus.DELIVERING.value,
                Order.updated_at <= cutoff,
            )
            .values(status=OrderStatus.PAID.value)
            .execution_options(synchronize_session=False)
        )
    if result.rowcount != 1:
        raise ValueError(DELIVERY_IN_PROGRESS)
    await session.commit()
    await session.refresh(order)


async def _resume_approved_payment(
    session: AsyncSession, payment: Payment, *, attempt: DeliveryAttempt | None = None
) -> Order | None:
    """Continue after APPROVED claim when credit/delivery never finished.

    Security invariants:
    - Never credit a wallet top-up twice (ledger reason check).
    - Never mint a second VPN user for an already-delivered order.
    - APPROVED + incomplete work is retriable; APPROVED + complete is terminal.
    """
    if payment.is_wallet_topup:
        topup_payment_id = int(payment.id)
        if await _wallet_topup_already_credited(session, payment):
            # A crash may have come between the credit and its bonus; granting is idempotent.
            await grant_after_topup(session, topup_payment_id)
            return None
        user = await session.get(BotUser, payment.user_id)
        if not user:
            payment.status = PaymentStatus.PENDING.value
            payment.reviewed_by = None
            payment.review_note = (
                payment.review_note or "wallet topup blocked: bot user missing"
            )
            await session.commit()
            raise ValueError(
                "کاربر پرداخت‌کننده برای شارژ کیف پول یافت نشد — تأیید لغو شد"
            )
        try:
            topup_shop = (
                int(payment.wallet_shop_id)
                if getattr(payment, "wallet_shop_id", None)
                else None
            )
            await credit_wallet(
                session,
                user,
                payment.amount,
                _wallet_topup_credit_reason(int(payment.id)),
                shop_id=topup_shop,
                idempotency_key=_wallet_topup_idempotency_key(int(payment.id)),
            )
        except Exception:
            payment.status = PaymentStatus.PENDING.value
            payment.reviewed_by = None
            payment.review_note = (
                payment.review_note or "wallet topup blocked: credit failed"
            )
            await session.commit()
            raise
        await grant_after_topup(session, topup_payment_id)
        return None

    if not payment.order_id:
        raise ValueError("این پرداخت قبلاً تأیید شده")
    order = await session.get(Order, payment.order_id)
    if not order:
        raise ValueError("این پرداخت قبلاً تأیید شده")

    note = _order_note(order)
    is_mutation = is_mutation_order_note(note)
    if order.status == OrderStatus.DELIVERED.value or (
        bool(order.service_id) and not is_mutation
    ):
        # Truly complete — do not re-run delivery / notifications as a new approve.
        raise ValueError("این پرداخت قبلاً تأیید شده")

    # Heal a crashed delivery back to PAID so fulfill can claim again; one still running is left alone.
    if order.status == OrderStatus.DELIVERING.value and not (
        bool(order.service_id) and not is_mutation
    ):
        await release_stale_delivery_claim(session, order)

    if order.status in {
        OrderStatus.PENDING.value,
        OrderStatus.AWAITING_RECEIPT.value,
        OrderStatus.AWAITING_APPROVAL.value,
    }:
        # Payment already APPROVED but order never flipped to PAID (crash between
        # claims). Finish the PAID claim idempotently, then fulfill.
        await session.execute(
            update(Payment)
            .where(
                Payment.order_id == order.id,
                Payment.id != int(payment.id),
                Payment.status == PaymentStatus.PENDING.value,
            )
            .values(
                status=PaymentStatus.REJECTED.value,
                review_note="superseded by approved payment",
            )
            .execution_options(synchronize_session=False)
        )
        paid_claim = await session.execute(
            update(Order)
            .where(
                Order.id == order.id,
                Order.status.in_(
                    [
                        OrderStatus.PENDING.value,
                        OrderStatus.AWAITING_RECEIPT.value,
                        OrderStatus.AWAITING_APPROVAL.value,
                    ]
                ),
            )
            .values(status=OrderStatus.PAID.value)
            .execution_options(synchronize_session=False)
        )
        if paid_claim.rowcount != 1:
            await session.refresh(order)
            if order.status not in {
                OrderStatus.PAID.value,
                OrderStatus.DELIVERING.value,
            }:
                raise ValueError("این سفارش قابل تأیید نیست")
        else:
            await session.commit()
            await session.refresh(order)

    if order.status == OrderStatus.PAID.value:
        return await fulfill_paid_order(session, order, attempt=attempt)

    raise ValueError("این پرداخت قبلاً تأیید شده")


async def _sync_payment_review_messages(
    session: AsyncSession, payment_id: int, *, bot=None
) -> None:
    try:
        from app.services.payment_review_messages import sync_review_messages

        async with session.begin_nested():
            await sync_review_messages(session, payment_id, bot=bot)
    except Exception:
        logger.warning("payment review sync failed payment=%s", payment_id, exc_info=True)


@outside_web_read_budget
async def approve_payment(
    session: AsyncSession,
    payment: Payment,
    reviewer_tg: int,
    *,
    bot=None,
    attempt: DeliveryAttempt | None = None,
    actor: StaffActor | None = None,
) -> Order | None:
    """Approve a pending payment; ``actor`` (web) or ``reviewer_tg`` (bot) is written to the staff log."""
    payment_id = int(payment.id)
    # DB-only claim: disable autoflush so a dirty in-memory status cannot
    # rewrite the row to pending before the conditional UPDATE runs.
    with session.no_autoflush:
        claim = await session.execute(
            update(Payment)
            .where(
                Payment.id == payment_id,
                Payment.status == PaymentStatus.PENDING.value,
            )
            .values(status=PaymentStatus.APPROVED.value, reviewed_by=reviewer_tg)
            .execution_options(synchronize_session=False)
        )
    if claim.rowcount != 1:
        # Force DB truth — expire_on_commit=False can keep a stale PENDING identity.
        fresh = (
            await session.execute(
                select(Payment)
                .where(Payment.id == payment_id)
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        if fresh and fresh.status == PaymentStatus.APPROVED.value:
            await _sync_payment_review_messages(session, payment_id, bot=bot)
            # Approved but credit/delivery may still be incomplete — resume safely.
            return await _resume_approved_payment(session, fresh, attempt=attempt)
        raise ValueError("این پرداخت قابل تأیید نیست")
    await session.refresh(payment)

    if payment.is_wallet_topup:
        user = await session.get(BotUser, payment.user_id)
        if not user:
            # Never leave an APPROVED top-up without a credit. Roll the claim
            # back so panel/bot can retry after the user row is restored.
            payment.status = PaymentStatus.PENDING.value
            payment.reviewed_by = None
            payment.review_note = (
                payment.review_note or "wallet topup blocked: bot user missing"
            )
            await session.commit()
            raise ValueError(
                "کاربر پرداخت‌کننده برای شارژ کیف پول یافت نشد — تأیید لغو شد"
            )
        try:
            topup_shop = (
                int(payment.wallet_shop_id)
                if getattr(payment, "wallet_shop_id", None)
                else None
            )
            await credit_wallet(
                session,
                user,
                payment.amount,
                _wallet_topup_credit_reason(int(payment.id)),
                shop_id=topup_shop,
                idempotency_key=_wallet_topup_idempotency_key(int(payment.id)),
            )
        except Exception:
            payment.status = PaymentStatus.PENDING.value
            payment.reviewed_by = None
            payment.review_note = (
                payment.review_note or "wallet topup blocked: credit failed"
            )
            await session.commit()
            raise
        await record_payment_decision(session, payment, None, action=ACTION_APPROVE, reviewer_tg=reviewer_tg, actor=actor)
        await session.commit()
        await grant_after_topup(session, payment_id)
        await _sync_payment_review_messages(session, payment_id, bot=bot)
        return None
    order = await session.get(Order, payment.order_id)
    if not order:
        await session.commit()
        await _sync_payment_review_messages(session, payment_id, bot=bot)
        return None
    # Order already fulfilled — roll THIS payment back to rejected (do not leave
    # a second APPROVED row that double-counts revenue).
    # Also block when service_id is set even if status was tampered away from
    # delivered (cancel/re-approve must never mint a second VPN user).
    note = _order_note(order)
    is_mutation = is_mutation_order_note(note)
    already_fulfilled = order.status in {
        OrderStatus.DELIVERED.value,
        OrderStatus.DELIVERING.value,
    } or (bool(order.service_id) and not is_mutation)
    if already_fulfilled:
        payment.status = PaymentStatus.REJECTED.value
        payment.review_note = payment.review_note or "order already delivered"
        await session.commit()
        await _sync_payment_review_messages(session, payment_id, bot=bot)
        raise ValueError("این سفارش قبلاً تحویل شده")
    # Reject sibling pending payments before committing the PAID claim
    await session.execute(
        update(Payment)
        .where(
            Payment.order_id == order.id,
            Payment.id != payment_id,
            Payment.status == PaymentStatus.PENDING.value,
        )
        .values(
            status=PaymentStatus.REJECTED.value,
            review_note="superseded by approved payment",
        )
        .execution_options(synchronize_session=False)
    )
    # Atomic PAID claim — exclude already-PAID so a concurrent wallet pay wins
    paid_claim = await session.execute(
        update(Order)
        .where(
            Order.id == order.id,
            Order.status.in_(
                [
                    OrderStatus.PENDING.value,
                    OrderStatus.AWAITING_RECEIPT.value,
                    OrderStatus.AWAITING_APPROVAL.value,
                ]
            ),
        )
        .values(status=OrderStatus.PAID.value)
        .execution_options(synchronize_session=False)
    )
    if paid_claim.rowcount != 1:
        await session.refresh(order)
        if order.status in {
            OrderStatus.PAID.value,
            OrderStatus.DELIVERING.value,
            OrderStatus.DELIVERED.value,
        }:
            # Another path already claimed payment — reject this approve
            payment.status = PaymentStatus.REJECTED.value
            payment.review_note = payment.review_note or "order already paid"
            await session.commit()
            await _sync_payment_review_messages(session, payment_id, bot=bot)
            raise ValueError("این سفارش قبلاً پرداخت شده")
        await session.commit()
        raise ValueError("این سفارش قابل تأیید نیست")
    await record_payment_decision(session, payment, order, action=ACTION_APPROVE, reviewer_tg=reviewer_tg, actor=actor)
    await session.commit()
    await session.refresh(order)
    await _sync_payment_review_messages(session, payment_id, bot=bot)
    return await fulfill_paid_order(session, order, attempt=attempt)


async def _close_rejected_order(session: AsyncSession, order_id: int, payment_id: int) -> None:
    """Free what a just-rejected order held and close its other open payments.

    The released discount puts the order back at full price; a gateway checkout opened at the
    discounted price must not stay payable for it.
    """
    await session.execute(
        update(Payment)
        .where(
            Payment.order_id == order_id,
            Payment.id != payment_id,
            Payment.status == PaymentStatus.PENDING.value,
        )
        .values(status=PaymentStatus.REJECTED.value, review_note="superseded: order rejected")
        .execution_options(synchronize_session=False)
    )
    rejected_order = await session.get(Order, order_id)
    if rejected_order is not None:
        await _release_order_discount(session, rejected_order)
        await _release_trial_claim_for_order(session, rejected_order)
        await discard_unsold_custom_plan(session, rejected_order)


async def reject_payment(
    session: AsyncSession,
    payment: Payment,
    reviewer_tg: int,
    note: str = "",
    *,
    bot=None,
    actor: StaffActor | None = None,
) -> None:
    """Reject a pending payment; ``actor`` (web) or ``reviewer_tg`` (bot) is written to the staff log."""
    payment_id = int(payment.id)
    with session.no_autoflush:
        claim = await session.execute(
            update(Payment)
            .where(
                Payment.id == payment_id,
                Payment.status == PaymentStatus.PENDING.value,
            )
            .values(
                status=PaymentStatus.REJECTED.value,
                reviewed_by=reviewer_tg,
                review_note=note,
            )
            .execution_options(synchronize_session=False)
        )
    if claim.rowcount != 1:
        await _sync_payment_review_messages(session, payment_id, bot=bot)
        raise ValueError("این پرداخت قابل رد نیست")
    if payment.order_id:
        order_rejected = await session.execute(
            update(Order)
            .where(
                Order.id == payment.order_id,
                Order.status.in_(
                    [
                        OrderStatus.PENDING.value,
                        OrderStatus.AWAITING_RECEIPT.value,
                        OrderStatus.AWAITING_APPROVAL.value,
                    ]
                ),
            )
            .values(status=OrderStatus.REJECTED.value)
            .execution_options(synchronize_session=False)
        )
        # A leftover receipt of an order already paid another way releases nothing the
        # order still holds (its discount, its trial claim, its custom plan).
        if order_rejected.rowcount == 1:
            await _close_rejected_order(session, int(payment.order_id), payment_id)
    order = await session.get(Order, int(payment.order_id)) if payment.order_id else None
    await record_payment_decision(session, payment, order, action=ACTION_REJECT, reviewer_tg=reviewer_tg, actor=actor)
    await session.commit()
    await _sync_payment_review_messages(session, payment_id, bot=bot)


_MANUAL_CANCEL_STATUSES = frozenset(
    {
        OrderStatus.PENDING.value,
        OrderStatus.AWAITING_RECEIPT.value,
        OrderStatus.AWAITING_APPROVAL.value,
        OrderStatus.REJECTED.value,
    }
)


async def cancel_order(
    session: AsyncSession, order: Order, *, note: str = "", only_if: ColumnElement[bool] | None = None
) -> Order:
    """Manually cancel an unpaid order; reject sibling pending payments.

    ``only_if`` adds a condition to the atomic status claim (a customer's own cancel adds «nothing paid»).

    Paid / delivering / delivered orders cannot be cancelled from the panel
    (would orphan provisioned services / skip refunds). Also blocked when a
    service was already linked or a payment was already approved — cancel then
    re-approve must never become a second delivery path.
    """
    order_id = int(order.id)
    note_txt = _order_note(order)
    is_mutation = is_mutation_order_note(note_txt)
    if order.service_id and not is_mutation:
        raise ValueError("این سفارش قبلاً تحویل شده و قابل لغو نیست")
    approved = (
        await session.execute(
            select(Payment.id)
            .where(
                Payment.order_id == order_id,
                Payment.status == PaymentStatus.APPROVED.value,
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if approved is not None:
        raise ValueError("پرداخت تأییدشده دارد — قابل لغو نیست")
    cond = [
        Order.id == order_id,
        Order.status.in_(tuple(_MANUAL_CANCEL_STATUSES)),
    ]
    if not is_mutation:
        cond.append(Order.service_id.is_(None))
    if only_if is not None:
        cond.append(only_if)
    with session.no_autoflush:
        claim = await session.execute(
            update(Order)
            .where(*cond)
            .values(status=OrderStatus.CANCELLED.value)
            .execution_options(synchronize_session=False)
        )
    if claim.rowcount != 1:
        raise ValueError("این سفارش قابل لغو نیست")
    reject_note = (note or "").strip() or "web order cancel"
    await session.execute(
        update(Payment)
        .where(
            Payment.order_id == order_id,
            Payment.status == PaymentStatus.PENDING.value,
        )
        .values(status=PaymentStatus.REJECTED.value, review_note=reject_note)
        .execution_options(synchronize_session=False)
    )
    await session.refresh(order)
    await _release_reserved_discount(session, order)
    await _release_trial_claim_for_order(session, order)
    await discard_unsold_custom_plan(session, order)
    await session.commit()
    await session.refresh(order)
    return order


async def reject_order(session: AsyncSession, order: Order, *, note: str = "") -> Order:
    """Reject an unpaid order (and pending payments) without going through a payment row."""
    order_id = int(order.id)
    with session.no_autoflush:
        claim = await session.execute(
            update(Order)
            .where(
                Order.id == order_id,
                Order.status.in_(
                    (
                        OrderStatus.PENDING.value,
                        OrderStatus.AWAITING_RECEIPT.value,
                        OrderStatus.AWAITING_APPROVAL.value,
                    )
                ),
            )
            .values(status=OrderStatus.REJECTED.value)
            .execution_options(synchronize_session=False)
        )
    if claim.rowcount != 1:
        raise ValueError("این سفارش قابل رد نیست")
    reject_note = (note or "").strip() or "web order reject"
    await session.execute(
        update(Payment)
        .where(
            Payment.order_id == order_id,
            Payment.status == PaymentStatus.PENDING.value,
        )
        .values(status=PaymentStatus.REJECTED.value, review_note=reject_note)
        .execution_options(synchronize_session=False)
    )
    await session.refresh(order)
    await _release_order_discount(session, order)
    await _release_trial_claim_for_order(session, order)
    await session.commit()
    await session.refresh(order)
    return order


@outside_web_read_budget
async def deliver_order(
    session: AsyncSession, order: Order, *, attempt: DeliveryAttempt | None = None
) -> Order:
    """Create the panel user(s) of a paid order; ``attempt`` learns what a failure left behind."""
    order_id = int(order.id)
    note = _order_note(order)
    # Defense-in-depth: mutation orders must never be sealed by mint-delivery.
    # Callers should use fulfill_paid_order; this guard prevents silent no-ops
    # that look like "wrong package" / "addon not applied".
    if is_mutation_order_note(note):
        raise ValueError(
            "این سفارش تمدید/افزونه/نمایندگی است — از مسیر fulfill استفاده کنید"
        )
    # If a prior delivery already linked services (even after status tampering),
    # never mint another PG user — just seal the order as delivered.
    if order.service_id:
        if order.status != OrderStatus.DELIVERED.value:
            order.status = OrderStatus.DELIVERED.value
            # The panel user exists: a charge an earlier attempt left open is now earned.
            await settle_charge(session, order_id, commit=False)
            await session.commit()
            await session.refresh(order)
        return order
    prior = (
        await session.execute(
            select(UserService)
            .where(
                UserService.remark == f"order:{order_id}",
                UserService.bot_user_id == order.user_id,
            )
            .order_by(UserService.id.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if prior is not None:
        order.service_id = prior.id
        order.status = OrderStatus.DELIVERED.value
        await settle_charge(session, order_id, commit=False)
        await session.commit()
        await session.refresh(order)
        return order
    # Atomic delivery claim (SQLite has no real row locks — status flip is the mutex)
    with session.no_autoflush:
        claim = await session.execute(
            update(Order)
            .where(
                Order.id == order_id,
                Order.status == OrderStatus.PAID.value,
                Order.service_id.is_(None),
            )
            .values(status=OrderStatus.DELIVERING.value)
            .execution_options(synchronize_session=False)
        )
    if claim.rowcount != 1:
        order = (
            await session.execute(
                select(Order)
                .where(Order.id == order_id)
                .options(selectinload(Order.plan), selectinload(Order.user))
            )
        ).scalar_one()
        if order.status == OrderStatus.DELIVERED.value:
            return order
        if order.service_id:
            order.status = OrderStatus.DELIVERED.value
            await session.commit()
            await session.refresh(order)
            return order
        raise ValueError("سفارش قابل تحویل نیست")
    await session.commit()
    order = (
        await session.execute(
            select(Order)
            .where(Order.id == order_id)
            .options(selectinload(Order.plan), selectinload(Order.user))
        )
    ).scalar_one()
    plan = order.plan
    if not plan:
        order.status = OrderStatus.PAID.value
        await session.commit()
        raise ValueError("plan missing")

    async def _release_delivery_claim(*, forget_saved_names: bool = False) -> None:
        values: dict[str, object] = {"status": OrderStatus.PAID.value}
        if forget_saved_names:
            # The panel holds none of the saved names for this order; a later attempt must not adopt them.
            values["renewal_snapshot"] = None
        await session.execute(
            update(Order)
            .where(
                Order.id == order_id,
                Order.status == OrderStatus.DELIVERING.value,
            )
            .values(**values)
            .execution_options(synchronize_session=False)
        )
        await session.commit()

    panel = {"touched": False, "orphan": False}
    charged_order_id: int | None = None
    try:
        # Every shop delivers under the platform's main admin; the order row carries the shop.
        pg = get_pg()
        qty = order_quantity(order)

        data_limit = None
        expire = None
        if plan.data_limit_gb is not None:
            data_limit = int(plan.data_limit_gb * (1024**3))
        if plan.duration_days:
            expire = int(time.time()) + plan.duration_days * 86400

        from app.services.pasarguard import build_user_create_payload, build_user_modify_payload, parse_group_ids

        group_ids = None
        if not plan.pg_template_id:
            group_ids = parse_group_ids(getattr(plan, "pg_group_ids", None))
            if not group_ids:
                raise ValueError(
                    "هیچ گروهی برای ساخت کاربر انتخاب نشده — در وب‌پنل برای پلن، گروه پاسارگارد را انتخاب کنید"
                )

        # The shop's cost is debited and committed before the first panel call.
        charged_order_id = await _reserve_shop_delivery(session, order, plan, quantity=qty)
        created_pg_ids: list[int] = []
        services: list[UserService] = []

        saved_names = _saved_create_usernames(order)
        chosen_name = (getattr(order, "requested_username", None) or None) if qty == 1 else None

        async def _username(name: str | None) -> str:
            # ``{id}`` = order id (catalog); ``buyer_id`` resolves ``{username}``.
            return await generate_pg_username(
                session,
                user_id=int(order.id),
                buyer_id=int(order.user_id),
                plan=plan,
                reseller_id=order.reseller_id,
                user=order.user,
                chosen_name=name,
            )

        async def _saved_username(index: int, name: str | None) -> str:
            username = await _username(name)
            saved_names[index] = username
            # Frozen before the panel call: a retry after a lost response reuses this name.
            order.renewal_snapshot = json.dumps({"kind": CREATE_SNAPSHOT_KIND, "usernames": saved_names})
            await session.commit()
            return username

        async def _create_panel_user(username: str, note: str) -> dict:
            panel["touched"] = True
            if plan.pg_template_id:
                payload = {
                    "username": username,
                    "user_template_id": plan.pg_template_id,
                    "note": note,
                }
                return await pg.create_user_from_template(payload)
            try:
                return await pg.create_user(
                    build_user_create_payload(
                        username=username,
                        group_ids=group_ids or [],
                        data_limit=data_limit,
                        expire_ts=expire,
                        note=note,
                    )
                )
            except PasarGuardError as exc:
                raise explain_missing_group(exc, group_ids or []) from exc

        async def _adopt_or_create(username: str, note: str) -> dict:
            """Retry a saved name; a user the lost attempt already created is delivered, not made twice."""
            try:
                return await _create_panel_user(username, note)
            except PasarGuardError as exc:
                if exc.status_code != USERNAME_TAKEN_STATUS:
                    raise
            existing = await pg.get_user_by_username(username)
            # Only a user this order made is adopted; someone else's user is never handed over.
            if not isinstance(existing, dict) or str(existing.get("note") or "") != note:
                raise ValueError(SAVED_NAME_TAKEN)
            return existing

        async def _create_one(index: int) -> UserService:
            # Lets a panel admin trace the user back to the order and the Telegram account that bought it.
            note = build_panel_user_note(
                order_id=int(order.id),
                telegram_id=getattr(order.user, "telegram_id", None),
                telegram_username=getattr(order.user, "username", None),
                index=index,
                quantity=qty,
            )
            username = saved_names.get(index)
            if username is not None:
                pg_user = await _adopt_or_create(username, note)
            else:
                pg_user, username = await create_with_name_fallback(
                    lambda name: _create_panel_user(name, note),
                    await _saved_username(index, chosen_name),
                    regenerate=(lambda: _saved_username(index, chosen_name_variant(chosen_name))) if chosen_name else None,
                )
            pg_uid = pg_user.get("id")
            if pg_uid:
                created_pg_ids.append(int(pg_uid))
            if plan.pg_template_id and _is_custom_order(order) and pg_uid:
                # A template brings its own volume and expiry; the buyer paid for the chosen ones.
                applied = await pg.modify_user_by_id(
                    int(pg_uid), build_user_modify_payload(data_limit=data_limit, expire_ts=expire)
                )
                if isinstance(applied, dict):
                    pg_user = {**pg_user, **applied}
            # A shop's service is known only by its local row, which needs the panel id.
            if order.reseller_id and not pg_uid:
                raise ValueError("ساخت کاربر پاسارگارد شناسه برنگرداند — تحویل لغو شد")

            sub_url = user_subscription_url(pg_user if isinstance(pg_user, dict) else None)
            service = UserService(
                bot_user_id=order.user_id,
                plan_id=plan.id,
                pg_user_id=pg_uid,
                pg_username=pg_user.get("username", username),
                subscription_url=sub_url,
                subscription_token=extract_sub_token(sub_url),
                remark=f"order:{order.id}",
                shop_id=order.reseller_id,
            )
            from app.services.bot_user_admin import sync_service_quota_cache

            plan_days = int(getattr(plan, "duration_days", 0) or 0) or None
            if isinstance(pg_user, dict):
                sync_service_quota_cache(
                    service, pg_user, fallback_duration_days=plan_days
                )
            else:
                sync_service_quota_cache(
                    service,
                    expire_ts=expire,
                    data_limit_bytes=data_limit,
                    fallback_duration_days=plan_days,
                )
            session.add(service)
            await session.flush()
            await ensure_member(session, order.user_id, order.reseller_id)
            return service

        try:
            for i in range(1, qty + 1):
                services.append(await _create_one(i))
        except Exception:
            # Roll back PG users created so far (atomic wholesale delivery)
            for pg_uid in reversed(created_pg_ids):
                try:
                    await pg.delete_user_by_id(int(pg_uid))
                except Exception:
                    # The created user stays on the panel: a retry must not create another.
                    panel["orphan"] = True
                    logger.warning("deliver_order: rollback delete failed order=%s", order_id, exc_info=True)
            # Drop flushed UserService rows so _release_delivery_claim() commit
            # cannot leave orphans pointing at deleted PG users.
            for svc in list(services):
                try:
                    await session.delete(svc)
                except Exception:
                    logger.debug("deliver_order: ignored failure", exc_info=True)
            services.clear()
            raise

        order.service_id = services[0].id if services else None
        order.status = OrderStatus.DELIVERED.value
        await settle_for_delivery(session, charged_order_id, commit=False)
        await session.commit()
        await session.refresh(order)
        # The order is committed as delivered. Each reward below is best effort, and a failed one rolls
        # the shared session back so the next one (cashback last) still runs.
        try:
            await _maybe_pay_referral_bonus(session, order)
        except Exception:
            logger.warning("referral bonus step failed order=%s", order_id, exc_info=True)
            await rollback_and_reload(session, order)
        try:
            from app.services.loyalty import consume_loyalty_discount_for_order, on_order_delivered

            await consume_loyalty_discount_for_order(session, order)
            await session.commit()
            await on_order_delivered(session, order)
        except Exception:
            logger.warning("loyalty on_order_delivered failed order=%s", order_id, exc_info=True)
            await rollback_and_reload(session, order)
        await grant_after_delivery(session, order)
        await issue_after_delivery(session, order)
        await _issue_referrer_coupon(session, order)
        await record_order_funnel(session, order, STEP_DELIVERED, key=f"delivered:order:{order.id}")
        return order
    except Exception as exc:
        # Fail closed: only a definite refusal proves the panel created nothing.
        panel_may_hold = bool(panel["orphan"]) or (
            panel["touched"] and not is_hard_panel_rejection(exc) and not is_unsent_panel_request(exc)
        )
        if attempt is not None:
            attempt.panel_may_hold_account = panel_may_hold
        try:
            await _release_delivery_claim(forget_saved_names=not panel_may_hold)
        except Exception:
            logger.debug("deliver_order: ignored failure", exc_info=True)
        await finish_failed_delivery(session, charged_order_id, panel_may_hold=panel_may_hold)
        raise


async def create_with_name_fallback(
    create: Callable[[str], Awaitable[dict]],
    username: str,
    *,
    regenerate: Callable[[], Awaitable[str]] | None,
) -> tuple[dict, str]:
    """Create the panel user; a chosen name the panel already holds gets a random ending.

    Returns the panel reply and the username actually used. The panel answers 409 before
    creating anything, so the second call cannot duplicate a user, and a paid order is
    never left undelivered because of the buyer's name.
    """
    try:
        return await create(username), username
    except PasarGuardError as exc:
        if regenerate is None or exc.status_code != USERNAME_TAKEN_STATUS:
            raise
        logger.info("chosen service name taken on the panel; adding a random ending")
    generated = await regenerate()
    return await create(generated), generated


MIN_TOPUP_AMOUNT = 1000
# Soft ceiling to prevent absurd pending top-ups / receipt spam.
MAX_TOPUP_AMOUNT = 500_000_000


async def create_wallet_topup(
    session: AsyncSession,
    user_id: int,
    amount: int,
    *,
    method: str = PaymentMethod.CARD.value,
    wallet_shop_id: int | None = None,
    request_key: str | None = None,
) -> Payment:
    if amount < MIN_TOPUP_AMOUNT:
        raise ValueError("حداقل مبلغ شارژ ۱۰۰۰ است")
    if amount > MAX_TOPUP_AMOUNT:
        raise ValueError("مبلغ شارژ بیش از حد مجاز است")
    from app.services.users import current_shop_reseller_id

    # Capture bot context at creation — settlement must not re-infer from
    # sticky user.reseller_id (that minted platform balance via shop keys).
    if wallet_shop_id is None:
        wallet_shop_id = current_shop_reseller_id()
    shop_id = int(wallet_shop_id) if wallet_shop_id else None
    payment = Payment(
        user_id=user_id,
        amount=amount,
        method=method,
        status=PaymentStatus.PENDING.value,
        is_wallet_topup=True,
        wallet_shop_id=shop_id,
        request_key=request_key,
    )
    session.add(payment)
    await session.commit()
    await session.refresh(payment)
    return payment


async def renew_service_with_plan(
    session: AsyncSession,
    *,
    user_id: int,
    service: UserService,
    plan: Plan,
    commit: bool = True,
    request_key: str | None = None,
    expected_price: int | None = None,
) -> Order:
    """Create a pending renewal order. Caller shows pay_methods (or uses pay_with_wallet)."""
    from app.services.service_renewals import validate_renewal_selection

    shop_rid = _shop_reseller_id()
    if request_key is not None:
        if not isinstance(request_key, str) or len(request_key) != 32 or any(c not in string.hexdigits for c in request_key):
            raise ValueError("شناسه درخواست تمدید نامعتبر است")
        existing = await session.scalar(select(Order).where(Order.renewal_request_key == request_key))
        if existing is not None:
            if (existing.user_id, existing.service_id, existing.plan_id, existing.reseller_id) != (user_id, service.id, plan.id, shop_rid):
                raise ValueError("درخواست تمدید نامعتبر است")
            return existing
    terms = await validate_renewal_selection(
        session, user_id=user_id, service=service, plan=plan, shop_id=shop_rid,
    )

    quote = await quote_product(session, plan, shop_id=shop_rid)
    assert_expected_price(quote, expected_price)
    cost_floor = 0
    if shop_rid:
        cost_floor = await precheck_shop_sale(session, shop_rid, await renewal_subject(session, shop_rid, plan))
    order = Order(
        user_id=user_id,
        plan_id=plan.id,
        amount=quote.price,
        status=OrderStatus.PENDING.value,
        note=f"renew:{service.id}",
        service_id=service.id,
        reseller_id=shop_rid,
        renewal_snapshot=json.dumps(terms),
        renewal_request_key=request_key,
    )
    if request_key is None:
        session.add(order)
    else:
        try:
            async with session.begin_nested():
                session.add(order)
                await session.flush()
        except IntegrityError:
            existing = await session.scalar(select(Order).where(Order.renewal_request_key == request_key))
            if existing is None:
                raise
            if (existing.user_id, existing.service_id, existing.plan_id, existing.reseller_id) != (user_id, service.id, plan.id, shop_rid):
                raise ValueError("درخواست تمدید نامعتبر است") from None
            return existing
    await apply_automatic_discounts(session, order, cost_floor=cost_floor)
    if commit:
        await session.commit()
        await session.refresh(order)
    else:
        await session.flush()
    return order


@dataclass(slots=True)
class _RenewalRun:
    """Mutable state of one ``apply_renewal`` attempt, shared with its failure path."""

    snapshot: dict | None
    had_saved_target: bool
    write_attempted: bool
    # A renewal without a snapshot has no saved target; its write is tracked for the shop charge.
    legacy_write_attempted: bool = False
    legacy_written: bool = False


async def _assert_renewal_matches_service(session: AsyncSession, order: Order, service: UserService) -> None:
    from app.services.service_automation import service_shop_id

    if (
        order.user_id != service.bot_user_id or order.service_id != service.id
        or await service_shop_id(session, service) != order.reseller_id
    ):
        raise ValueError("سفارش و سرویس تمدید متعلق به یک فروشگاه و مشتری نیستند")
    if not service.pg_user_id or (service.remark or "").strip() == "linked":
        raise ValueError("تمدید این سرویس ممکن نیست")


async def _claim_renewal_order(session: AsyncSession, order: Order, service: UserService) -> bool:
    """Atomically move a paid renewal to DELIVERING; False means it was already delivered."""
    from app.services.service_cancellations import lock_service_mutation

    order_id = int(order.id)
    try:
        with session.no_autoflush:
            await lock_service_mutation(session, service.id)
            claim = await session.execute(
                update(Order)
                .where(Order.id == order_id, Order.status == OrderStatus.PAID.value)
                .values(status=OrderStatus.DELIVERING.value, service_mutation_pending=True)
                .execution_options(synchronize_session=False)
            )
    except IntegrityError as exc:
        await session.rollback()
        await session.refresh(order)
        raise ValueError("تغییر دیگری برای این سرویس در حال انجام یا بررسی است") from exc
    if claim.rowcount != 1:
        await session.refresh(order)
        if order.status == OrderStatus.DELIVERED.value:
            return False
        raise ValueError("سفارش تمدید قابل پردازش نیست")
    await session.commit()
    await session.refresh(order)
    return True


async def _release_renewal_claim(session: AsyncSession, order: Order, run: _RenewalRun) -> None:
    """Return a DELIVERING renewal to PAID; keep the quota lock once a panel write may have happened."""
    await session.execute(
        update(Order)
        .where(Order.id == int(order.id), Order.status == OrderStatus.DELIVERING.value)
        .values(status=OrderStatus.PAID.value, service_mutation_pending=bool(run.snapshot and run.write_attempted))
        .execution_options(synchronize_session=False)
    )
    await session.commit()
    await session.refresh(order)


async def _renewal_panel_client(session: AsyncSession, order: Order, service: UserService):
    """The main panel client, once the service is proven to be the order's shop's."""
    await assert_service_in_shop(session, service, int(order.reseller_id) if order.reseller_id else None)
    if not service.pg_user_id:
        raise ValueError("service has no panel user")
    return get_pg()


async def _renewal_targets(pg, service: UserService, plan: Plan, snapshot: dict | None):
    """Return ``(payload, data_limit, expire)``.

    ``payload`` is the absolute panel target for snapshot renewals (``None`` for
    legacy orders).
    """
    if snapshot is None:
        data_limit = int(plan.data_limit_gb * (1024**3)) if plan.data_limit_gb is not None else None
        expire = int(time.time()) + plan.duration_days * 86400 if plan.duration_days else None
        return None, data_limit, expire
    if snapshot.get("version") != 1:
        raise ValueError("اطلاعات سفارش تمدید نامعتبر است")
    payload = snapshot.get("target")
    if payload is None:
        from app.services.service_renewals import calculate_renewal

        result = calculate_renewal(await pg.get_user_by_id(service.pg_user_id), snapshot)
        payload = result["payload"]
        # Saved with the target before the panel write, so a retry keeps the same period start.
        snapshot["period_start"] = result["period_start"]
    return payload, payload["data_limit"], payload["expire"]


async def _started_on_hold_renewal(pg, service: UserService, snapshot: dict, payload: dict) -> dict | None:
    """Return the live panel user when an earlier attempt already applied the on-hold target.

    ``None`` means the user is still on hold, so the target must be written.
    Anything that does not match the saved target needs operator review.
    """
    from app.services.formatting import hold_duration_from_info, is_on_hold_status, parse_expire
    from app.services.service_live_info import validate_service_info
    from app.services.service_renewals import RenewalPendingReview

    live = validate_service_info(await pg.get_user_by_id(service.pg_user_id))
    if live.get("error"):
        raise RenewalPendingReview()
    if is_on_hold_status(live["status"]):
        return None
    live_expire = parse_expire(live.get("expire", live.get("expire_date")))
    duration = payload["on_hold_expire_duration"]
    started_expire = int(live_expire.timestamp()) if live_expire else 0
    matches_target = (
        live["status"] == "active"
        and int(live["data_limit"] or 0) == payload["data_limit"]
        and hold_duration_from_info(live) == duration
        and snapshot["prepared_at"] + duration - 1 <= started_expire <= int(time.time()) + duration + 1
    )
    if not matches_target:
        raise RenewalPendingReview()
    return live


async def _write_renewal_target(
    session: AsyncSession, order: Order, pg, service: UserService, run: _RenewalRun, payload: dict,
) -> dict:
    """Freeze the absolute target on the order, then write it to the panel."""
    snapshot = run.snapshot
    snapshot["target"] = payload
    if not run.had_saved_target:
        snapshot["prepared_at"] = int(time.time())
    order.renewal_snapshot = json.dumps(snapshot)
    await session.commit()
    # From here a retry must reuse the saved target instead of recomputing it.
    run.write_attempted = True
    pg_user = None
    if run.had_saved_target and payload["status"] == "on_hold":
        pg_user = await _started_on_hold_renewal(pg, service, snapshot, payload)
    if pg_user is None:
        pg_user = await pg.modify_user_by_id(service.pg_user_id, payload)
    return {**payload, **(pg_user if isinstance(pg_user, dict) else {})}


async def _write_legacy_renewal(pg, service: UserService, plan: Plan, *, data_limit: int | None, expire: int | None):
    if plan.pg_template_id:
        return await pg.modify_user_with_template(service.pg_user_id, {"user_template_id": plan.pg_template_id})
    return await pg.modify_user_by_id(
        service.pg_user_id, {"status": "active", "data_limit": data_limit, "expire": expire},
    )


def _record_renewed_service(
    service: UserService, plan: Plan, pg_user, run: _RenewalRun, *, data_limit: int | None, expire: int | None,
) -> None:
    from app.services.bot_user_admin import sync_service_quota_cache

    sub_url = user_subscription_url(pg_user if isinstance(pg_user, dict) else None) or service.subscription_url
    service.subscription_url = sub_url
    service.subscription_token = extract_sub_token(sub_url)
    service.plan_id = plan.id
    service.notified_expire = False
    service.notified_traffic = False
    seconds = run.snapshot["duration_seconds"] if run.snapshot else int(getattr(plan, "duration_days", 0) or 0) * 86400
    plan_days = seconds // 86400 or None
    if isinstance(pg_user, dict):
        sync_service_quota_cache(service, pg_user, fallback_duration_days=plan_days)
    else:
        sync_service_quota_cache(
            service, expire_ts=expire, data_limit_bytes=data_limit, fallback_duration_days=plan_days,
        )
    _record_period_start(service, run.snapshot, data_limit=data_limit)


def _record_period_start(service: UserService, snapshot: dict | None, *, data_limit: int | None) -> None:
    """Open the new period on the service (legacy orders without a snapshot keep raw numbers)."""
    start = (snapshot or {}).get("period_start")
    if not isinstance(start, dict):
        clear_period_start(service)
        return
    record_period_start(
        service, used=start.get("used"), lifetime=start.get("lifetime"), finite_limit=bool(data_limit),
    )


async def _notify_renewal_delivered(session: AsyncSession, order: Order) -> None:
    try:
        from app.services.loyalty import consume_loyalty_discount_for_order, on_order_delivered

        await consume_loyalty_discount_for_order(session, order)
        await session.commit()
        await on_order_delivered(session, order)
    except Exception:
        logger.warning("loyalty on_order_delivered renew failed order=%s", order.id, exc_info=True)
    await grant_after_delivery(session, order)
    await issue_after_delivery(session, order)
    await queue_auto_renew_offer(session, order)


async def _release_failed_renewal(session: AsyncSession, order: Order, run: _RenewalRun, exc: Exception) -> bool:
    """Undo the claim after a failed attempt; True when the panel outcome is unknown."""
    from app.services.pasarguard import PasarGuardError

    # A rejected request has a known outcome; transport and DB failures do not.
    rejected = isinstance(exc, PasarGuardError) and exc.status_code in (400, 401, 403, 404, 422)
    if rejected and not run.had_saved_target:
        run.write_attempted = False
        if run.snapshot is not None:
            run.snapshot.pop("target", None)
            order.renewal_snapshot = json.dumps(run.snapshot)
    try:
        if not session.is_active:
            await session.rollback()
        await _release_renewal_claim(session, order, run)
    except Exception:
        logger.warning("renewal claim release failed order=%s", order.id, exc_info=True)
    return run.snapshot is not None and run.write_attempted


@outside_web_read_budget
async def apply_renewal(
    session: AsyncSession, order: Order, service: UserService, plan: Plan,
    *, reset_traffic: bool = False,
) -> Order:
    from app.services.service_renewals import RenewalPendingReview

    snapshot_raw = getattr(order, "renewal_snapshot", None)
    snapshot = json.loads(snapshot_raw) if snapshot_raw else None
    if snapshot is not None:
        await _assert_renewal_matches_service(session, order, service)
    if not await _claim_renewal_order(session, order, service):
        return order

    had_saved_target = bool(snapshot and snapshot.get("target"))
    run = _RenewalRun(snapshot=snapshot, had_saved_target=had_saved_target, write_attempted=had_saved_target)
    charged_order_id: int | None = None
    try:
        # The shop's cost is debited and committed before the first panel call.
        charged_order_id = await reserve_for_delivery(
            session, order, lambda shop_id: renewal_subject(session, shop_id, plan)
        )
        pg = await _renewal_panel_client(session, order, service)
        payload, data_limit, expire = await _renewal_targets(pg, service, plan, snapshot)
        if snapshot is not None:
            pg_user = await _write_renewal_target(session, order, pg, service, run, payload)
        else:
            run.legacy_write_attempted = True
            pg_user = await _write_legacy_renewal(pg, service, plan, data_limit=data_limit, expire=expire)
            run.legacy_written = True
            if reset_traffic:
                await pg.reset_user_by_id(service.pg_user_id)
        _record_renewed_service(service, plan, pg_user, run, data_limit=data_limit, expire=expire)
        order.status = OrderStatus.DELIVERED.value
        order.service_mutation_pending = False
        await settle_for_delivery(session, charged_order_id, commit=False)
        await session.commit()
        await session.refresh(order)
        await _notify_renewal_delivered(session, order)
        return order
    except Exception as exc:
        pending_review = await _release_failed_renewal(session, order, run, exc)
        # Once the legacy write succeeded, a later refusal (the traffic reset) does not undo it.
        legacy_may_hold = run.legacy_written or (run.legacy_write_attempted and not is_hard_panel_rejection(exc))
        await finish_failed_delivery(session, charged_order_id, panel_may_hold=pending_review or legacy_may_hold)
        if pending_review:
            raise RenewalPendingReview() from exc
        raise
