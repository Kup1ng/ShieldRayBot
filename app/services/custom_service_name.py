"""The buyer names a new service before paying.

When the platform grants a shop ``custom_service_name`` (or turns on
``custom_service_name_enabled`` for its own bot), choosing a plan leads to a
required name step (a typed name or «🎲 اسم تصادفی») before the payment screen. In
the Mini App every buyer may name the service; there the name is required only where
the step above is on. The name is stored on the order and takes the place of the naming pattern's ``{random}``
part at delivery, so the shop's prefix and suffix stay.

The name is English letters and digits, 3 to 16 characters, without spaces. A name that
breaks a rule, or that is already in use, is refused with a message that says why
(``ServiceNameError``) and the buyer picks another; nothing is renamed at checkout. Only
at delivery, when the buyer can no longer be asked, a name the panel took in the
meantime gets a short random ending (see ``orders.create_with_name_fallback``).
"""

from __future__ import annotations

import re
import secrets
import string

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Order, OrderStatus, Plan, UserService
from app.services.orders import generate_pg_username, is_mutation_order_note
from app.services.resellers import get_reseller_profile, has_perm
from app.services.users import get_all_settings, on

# Platform bot switch (main bot settings); shops use the permission below.
SETTING_KEY = "custom_service_name_enabled"
PERMISSION = "custom_service_name"
# 3 is the PasarGuard minimum for a username; 16 leaves room for a shop's prefix and suffix.
MIN_LENGTH = 3
MAX_LENGTH = 16
RANDOM_NAME_LENGTH = 8
# ASCII only: a unicode-aware test (``str.isalnum``) would let Persian digits and other scripts through.
_NAME_CHARS_RE = re.compile(r"[A-Za-z0-9]*")
_EDITABLE_STATUSES = (
    OrderStatus.PENDING.value,
    OrderStatus.REJECTED.value,
    OrderStatus.AWAITING_RECEIPT.value,
)
_HELD_STATUSES = (*_EDITABLE_STATUSES, OrderStatus.PAID.value, OrderStatus.DELIVERING.value)

# The three rules the buyer sees under the field; the messages below say which one was broken.
NAME_RULES = (
    "• حداکثر ۱۶ کاراکتر شامل حروف و اعداد انگلیسی\n"
    "• استفاده از فاصله مجاز نیست\n"
    "• نام کاربری تکراری مجاز نیست"
)
NAME_HAS_SPACE = "استفاده از فاصله در نام سرویس مجاز نیست."
NAME_BAD_CHARACTERS = "نام سرویس فقط حروف و اعداد انگلیسی می‌پذیرد."
NAME_TOO_LONG = "نام سرویس حداکثر ۱۶ کاراکتر است."
NAME_TOO_SHORT = "نام سرویس دست‌کم ۳ کاراکتر است."
NAME_TAKEN = "این نام قبلاً استفاده شده است؛ نام دیگری انتخاب کنید."
ORDER_LOCKED = "نام این سفارش دیگر قابل تغییر نیست."
NAME_REQUIRED = "نام سرویس را وارد کنید."


class ServiceNameError(ValueError):
    """The buyer's name was refused (rule broken, already in use, or missing); the message says why."""


def _is_nameable(order: Order | None) -> bool:
    return (
        isinstance(order, Order)
        and order.plan_id is not None
        and int(order.quantity or 1) == 1
        and not is_mutation_order_note(order.note)
        and order.status in _EDITABLE_STATUSES
    )


async def name_step_enabled(session: AsyncSession, shop_id: int | None) -> bool:
    """Whether purchases in this shop (None: the platform) require a service name.

    A shop follows its ``custom_service_name`` permission, which the platform grants
    next to ``free_checkout``; the platform follows its own bot setting.
    """
    if shop_id is None:
        return on((await get_all_settings(session, reseller_id=None)).get(SETTING_KEY))
    profile = await get_reseller_profile(session, int(shop_id))
    return bool(profile and profile.is_active and has_perm(profile, PERMISSION))


async def offers_custom_name(session: AsyncSession, order: Order | None) -> bool:
    """Whether this order goes through the name step."""
    if not _is_nameable(order):
        return False
    return await name_step_enabled(session, int(order.reseller_id) if order.reseller_id else None)


async def needs_service_name(session: AsyncSession, order: Order | None) -> bool:
    """The name step is required and has not been answered yet."""
    return await offers_custom_name(session, order) and not order.requested_username


def normalize_service_name(raw: str | None) -> str:
    """The lower-case name, or ``ServiceNameError`` saying which rule it breaks."""
    text = (raw or "").strip().lstrip("@")
    if any(char.isspace() for char in text):
        raise ServiceNameError(NAME_HAS_SPACE)
    if not _NAME_CHARS_RE.fullmatch(text):
        raise ServiceNameError(NAME_BAD_CHARACTERS)
    if len(text) > MAX_LENGTH:
        raise ServiceNameError(NAME_TOO_LONG)
    if len(text) < MIN_LENGTH:
        raise ServiceNameError(NAME_TOO_SHORT)
    return text.lower()


def random_service_name() -> str:
    """A name for «🎲 اسم تصادفی»: a letter, then letters and digits."""
    rest = string.ascii_lowercase + string.digits
    return secrets.choice(string.ascii_lowercase) + "".join(
        secrets.choice(rest) for _ in range(RANDOM_NAME_LENGTH - 1)
    )


async def preview_username(session: AsyncSession, order: Order, name: str) -> str:
    """The panel username delivery will try for this order with ``name``."""
    plan = await session.get(Plan, int(order.plan_id))
    return await generate_pg_username(
        session,
        user_id=int(order.id),
        buyer_id=int(order.user_id),
        plan=plan,
        reseller_id=order.reseller_id,
        chosen_name=name,
    )


async def _name_in_use(session: AsyncSession, order: Order, name: str, username: str) -> bool:
    """Another service already has this username, or another open order in the shop chose the name."""
    # Deliberately global: one PasarGuard panel serves every shop, and panel usernames
    # are unique across it, so another shop's service blocks the name too.
    taken = await session.scalar(
        select(UserService.id).where(func.lower(UserService.pg_username) == username.lower()).limit(1)
    )
    if taken is not None:
        return True
    shop = Order.reseller_id.is_(None) if order.reseller_id is None else Order.reseller_id == int(order.reseller_id)
    claimed = await session.scalar(
        select(Order.id)
        .where(Order.requested_username == name, Order.id != int(order.id), shop, Order.status.in_(_HELD_STATUSES))
        .limit(1)
    )
    return claimed is not None


async def _store_name(session: AsyncSession, order_id: int, *, buyer_id: int, name: str | None) -> None:
    # A savepoint, so a lost race undoes only this write and leaves the caller's objects loaded.
    async with session.begin_nested():
        result = await session.execute(
            update(Order)
            .where(
                Order.id == order_id,
                Order.user_id == int(buyer_id),
                Order.status.in_(_EDITABLE_STATUSES),
            )
            .values(requested_username=name)
            .execution_options(synchronize_session=False)
        )
    if result.rowcount != 1:
        raise ServiceNameError(ORDER_LOCKED)
    await session.commit()


async def set_service_name(session: AsyncSession, order: Order, *, buyer_id: int, raw: str | None) -> str:
    """Store the name on the buyer's own unpaid order; returns the panel username.

    A name already in use is refused with ``NAME_TAKEN``. Two buyers sending the same
    name at the same moment both pass the lookup; the unique index on open orders
    refuses the second write, which is reported the same way.
    """
    name = normalize_service_name(raw)
    username = await preview_username(session, order, name)
    if await _name_in_use(session, order, name, username):
        raise ServiceNameError(NAME_TAKEN)
    try:
        await _store_name(session, int(order.id), buyer_id=buyer_id, name=name)
    except IntegrityError:
        raise ServiceNameError(NAME_TAKEN) from None
    await session.refresh(order)
    return username


async def name_order_at_checkout(session: AsyncSession, order: Order, *, buyer_id: int, raw: str | None) -> None:
    """Checkout outside the bot (Mini App): store, change or drop the name the buyer chose.

    Any buyer may name the service there; a blank field keeps the shop's naming pattern
    unless the shop requires a name, which fails before payment. An invalid or taken name
    fails too. Until the order is paid the buyer may go back and change the name: a
    different name renames the order under the same rules, the name it already holds is a
    no-op (a repeated request stays safe), and a field sent empty where a name is optional
    drops the name again. A request that sends no name at all (``None``) leaves a stored
    name as it is. An order that is paid, being delivered or cannot carry a name is left
    as it is.
    """
    if not _is_nameable(order) or (raw is None and order.requested_username):
        return
    if not (raw or "").strip():
        if await offers_custom_name(session, order):
            raise ServiceNameError(NAME_REQUIRED)
        if order.requested_username:
            await _store_name(session, int(order.id), buyer_id=buyer_id, name=None)
            await session.refresh(order)
        return
    if normalize_service_name(raw) != order.requested_username:
        await set_service_name(session, order, buyer_id=buyer_id, raw=raw)
