"""Shared bot authorization helpers: who is the Owner, which PasarGuard surfaces the Owner may open."""

from __future__ import annotations

import inspect
from typing import Any, Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import BotUser
from app.services import bot_feedback_texts as feedback
import logging

logger = logging.getLogger(__name__)

# Single Owner-only denial copy.
OWNER_REQUIRED_MESSAGE = feedback.SYSTEM_OWNER_REQUIRED

# PasarGuard pages the Owner may open from the bot (never overview/admins/backup).
MIGRATED_PG_PAGES = frozenset(
    {"pg_users", "pg_nodes", "pg_hosts", "pg_templates", "pg_groups"}
)

# reply_nav _soft_admin callback ids that use the shared PG gate (not Owner-only).
MIGRATED_PG_SOFT_CALLBACKS = frozenset(
    {
        "adm:pg",
        "adm:pg:users",
        "adm:pg:search",
        "adm:pg:create",
        "adm:pg:nodes",
        "adm:pg:group",
        "adm:pg:template",
    }
)

def is_platform_admin(user: BotUser | None) -> bool:
    """True when the Telegram user is a platform admin (role or ADMIN_IDS).

    Candidate check only: does **not** grant Owner authority by itself.
    Sensitive admin routers must use ``is_bot_owner``.
    Independent of the Web ``web_admin.json`` identity store.
    """
    from app.services.platform_identity import is_bot_platform_admin

    return is_bot_platform_admin(user)


def is_bot_owner(user: BotUser | None, *, is_reseller_bot: bool = False) -> bool:
    """True when the Telegram user is the Owner of the main bot (``ADMIN_IDS``).

    Shop/reseller bots always deny, and a sticky ``BotUser.role=admin`` alone is
    legacy metadata, not Owner.
    """
    from app.services.platform_identity import is_bot_owner as _is_bot_owner

    return _is_bot_owner(user, is_reseller_bot=is_reseller_bot)


def owner_bot_staff(user: BotUser | None, *, is_reseller_bot: bool = False) -> dict[str, Any] | None:
    """Web-shaped staff dict of the main-bot Owner, or ``None`` for anyone else."""
    from app.services.platform_identity import bot_owner_staff

    if user is None or not is_bot_owner(user, is_reseller_bot=is_reseller_bot):
        return None
    return bot_owner_staff(user)


def is_migrated_pg_soft_callback(data: str | None) -> bool:
    """True when reply-nav may invoke a 4B–4E PG family handler without Owner."""
    raw = (data or "").strip()
    if not raw:
        return False
    if raw in MIGRATED_PG_SOFT_CALLBACKS:
        return True
    return False

async def notify_owner_required(*, callback=None, message=None) -> None:
    if callback is not None:
        try:
            await callback.answer(OWNER_REQUIRED_MESSAGE, show_alert=True)
        except Exception:
            logger.debug("notify_owner_required: ignored failure", exc_info=True)
        return
    if message is not None:
        try:
            await message.answer(OWNER_REQUIRED_MESSAGE + ".")
        except Exception:
            logger.debug("notify_owner_required: ignored failure", exc_info=True)

async def owner_enriched_staff(user: BotUser | None, *, is_reseller_bot: bool = False) -> dict[str, Any] | None:
    """The Owner's staff dict with the main admin's live PasarGuard capabilities attached."""
    from app.services.pg_access import enrich_platform_admin_staff

    staff = owner_bot_staff(user, is_reseller_bot=is_reseller_bot)
    if staff is None:
        return None
    return await enrich_platform_admin_staff(staff)


async def require_bot_owner(
    db_user: BotUser | None,
    *,
    is_reseller_bot: bool = False,
    callback=None,
    message=None,
    notify: bool = True,
) -> bool:
    """Final Owner-only gate: never ``role=admin``; the same Owner as Web ``require_admin``."""
    if is_bot_owner(db_user, is_reseller_bot=is_reseller_bot):
        return True
    if notify:
        await notify_owner_required(callback=callback, message=message)
    return False

async def bot_admin_settings_in_flow(event: Any, data: dict[str, Any]) -> bool:
    """True when a settings inline/FSM step continues owner-gated reply navigation.

    Reply-nav opens Settings after ``_deny_unless_owner`` and sets
    ``NAV_ADMIN_SETTINGS``. Re-running the Owner gate on every
    ``adm:st:*`` callback or ``SettingsStates`` message falsely denied the real
    operator with «دسترسی مالک سیستم لازم است» even though they were already
    inside Settings.
    """
    state = data.get("state")
    if state is None:
        return False
    from app.bot import menu_nav as nav

    try:
        level = await nav.get_nav_level(state)
    except Exception:
        return False
    if level not in (
        nav.NAV_ADMIN_SETTINGS,
        nav.NAV_ADMIN,
        nav.NAV_ADMIN_SYSTEM,
    ):
        return False

    cb_data = getattr(event, "data", None) or ""
    if cb_data.startswith("adm:st:") or cb_data in ("adm:settings", "adm:st:hub"):
        return True

    try:
        cur = await state.get_state()
    except Exception:
        cur = None
    if cur and "SettingsStates" in str(cur):
        return True
    return False

def _owner_handler_signature(fn: Callable[..., Awaitable[Any]]) -> inspect.Signature:
    """Aiogram follows ``inspect.signature`` → ``__wrapped__``, so extra DI
    params on the wrapper are invisible unless ``__signature__`` is set.

    Handlers that omit ``db_user`` / ``is_reseller_bot`` must still receive
    them or the Owner check fail-closes.
    """
    orig = inspect.signature(fn)
    names = set(orig.parameters)
    extras: list[inspect.Parameter] = []
    for name, annotation, default in (
        ("db_user", BotUser | None, None),
        ("is_reseller_bot", bool, False),
    ):
        if name in names:
            continue
        extras.append(
            inspect.Parameter(
                name,
                inspect.Parameter.KEYWORD_ONLY,
                default=default,
                annotation=annotation,
            )
        )
    if not extras:
        return orig
    new_params: list[inspect.Parameter] = []
    var_kw: inspect.Parameter | None = None
    for param in orig.parameters.values():
        if param.kind == inspect.Parameter.VAR_KEYWORD:
            var_kw = param
            continue
        new_params.append(param)
    new_params.extend(extras)
    if var_kw is not None:
        new_params.append(var_kw)
    return orig.replace(parameters=new_params)

def require_bot_owner_handler(fn: Callable[..., Awaitable[Any]]):
    """Decorator: the Owner is required before the wrapped Bot handler runs.

    ``role=admin`` / ``is_platform_admin`` are never sufficient. Shop bots deny.
    Injects ``db_user`` and ``is_reseller_bot`` even when the original signature
    omitted them so reply-nav and the dispatcher share the same check.

    Do not set ``__wrapped__``: aiogram 3.x ``inspect.unwrap`` would reach the
    inner handler, drop ``db_user`` from DI, and false-deny the real Owner.
    """
    orig_sig = inspect.signature(fn)

    async def wrapper(*args: Any, **kwargs: Any):
        from aiogram.types import CallbackQuery, Message

        db_user = kwargs.get("db_user")
        is_reseller_bot = bool(kwargs.get("is_reseller_bot", False))
        callback = None
        message = None
        for value in (*args, *kwargs.values()):
            if db_user is None and isinstance(value, BotUser):
                db_user = value
            if value is None or isinstance(value, (BotUser, AsyncSession)):
                continue
            if callback is None and (
                isinstance(value, CallbackQuery)
                or (
                    callable(getattr(value, "answer", None))
                    and hasattr(value, "data")
                )
            ):
                callback = value
            elif message is None and (
                isinstance(value, Message)
                or (
                    callable(getattr(value, "answer", None))
                    and hasattr(value, "text")
                    and not hasattr(value, "data")
                )
            ):
                message = value
        if not await require_bot_owner(
            db_user,
            is_reseller_bot=is_reseller_bot,
            callback=callback,
            message=message,
        ):
            return None
        call_kwargs = {k: v for k, v in kwargs.items() if k in orig_sig.parameters}
        bound = orig_sig.bind_partial(*args, **call_kwargs)
        if "db_user" in orig_sig.parameters and "db_user" not in bound.arguments:
            call_kwargs["db_user"] = db_user
        if (
            "is_reseller_bot" in orig_sig.parameters
            and "is_reseller_bot" not in bound.arguments
        ):
            call_kwargs["is_reseller_bot"] = is_reseller_bot
        return await fn(*args, **call_kwargs)

    wrapper.__signature__ = _owner_handler_signature(fn)
    wrapper.__name__ = getattr(fn, "__name__", "wrapper")
    wrapper.__doc__ = fn.__doc__
    wrapper.__module__ = fn.__module__
    wrapper.__qualname__ = getattr(fn, "__qualname__", wrapper.__name__)
    return wrapper

async def bot_migrated_pg_features(
    db_user: BotUser | None,
    *,
    is_reseller_bot: bool = False,
) -> frozenset[str]:
    """PG page keys the bot actor may open: the Owner's live main-admin features.

    A shop has no panel admin of its own, so shop bots and shop owners get none.
    """
    if not is_bot_owner(db_user, is_reseller_bot=is_reseller_bot):
        return frozenset()
    return await platform_pg_features()


async def bot_may_open_pg_hub(
    db_user: BotUser | None,
    *,
    is_reseller_bot: bool = False,
) -> bool:
    feats = await bot_migrated_pg_features(db_user, is_reseller_bot=is_reseller_bot)
    return bool(feats)


async def bot_pg_can_create_user(
    db_user: BotUser | None,
    *,
    is_reseller_bot: bool = False,
) -> bool:
    """PasarGuard ``users.create`` for this bot actor."""
    return await bot_pg_user_action_allowed(db_user, "create", is_reseller_bot=is_reseller_bot)


async def bot_pg_can_list_users(
    db_user: BotUser | None,
    *,
    is_reseller_bot: bool = False,
) -> bool:
    """PasarGuard ``users.read``: the user list and search for this bot actor."""
    return await bot_pg_user_action_allowed(db_user, "read", is_reseller_bot=is_reseller_bot)


async def bot_pg_user_action_allowed(
    db_user: BotUser | None,
    action: str,
    *,
    is_reseller_bot: bool = False,
) -> bool:
    """Whether the Owner's main PasarGuard admin allows this user action."""
    if not is_bot_owner(db_user, is_reseller_bot=is_reseller_bot):
        return False
    return await can_platform_pg_user_action(db_user, action)


def can_shop_feature(
    key: str,
    *,
    profile: Any = None,
    db_user: BotUser | None = None,
) -> bool:
    """Bot shop feature check — same source of truth as Web ``require_perm`` / ``can_shop``.

    Platform Owner/Admin → allow. Otherwise uses ``web_permissions`` via authz
    (never Owner fallback, never ``bot_permissions`` column).
    """
    from app.services.authz import shop_feature_allowed

    if is_platform_admin(db_user):
        return shop_feature_allowed(key=key, role="admin")
    role = None
    if db_user is not None:
        role = db_user.role
    return shop_feature_allowed(key=key, profile=profile, role=role)

async def platform_pg_features() -> frozenset[str]:
    """Live PG menu keys for the env installer account (Hybrid fail-closed)."""
    from app.services.pg_access import resolve_platform_pg_capabilities

    caps = await resolve_platform_pg_capabilities()
    return frozenset(caps.get("features") or [])

async def can_platform_pg_page(db_user: BotUser | None, key: str) -> bool:
    """True when platform bot admin may open a PasarGuard bot surface."""
    if not is_platform_admin(db_user):
        return False
    return key in await platform_pg_features()

async def can_platform_pg_action(db_user: BotUser | None, resource: str, action: str) -> bool:
    if not is_platform_admin(db_user):
        return False
    from app.services.authz import authz_from_staff, can_pg_action
    from app.services.pg_access import resolve_platform_pg_capabilities, staff_from_platform_caps

    caps = await resolve_platform_pg_capabilities()
    if not caps.get("ok"):
        return False
    return can_pg_action(authz_from_staff(staff_from_platform_caps(caps)), resource, action)

async def can_platform_pg_user_action(db_user: BotUser | None, action: str) -> bool:
    """PasarGuard user action for the platform account (``read``, ``create``, …)."""
    if not is_platform_admin(db_user):
        return False
    from app.services.authz import authz_from_staff, can_pg_user_action
    from app.services.pg_access import resolve_platform_pg_capabilities, staff_from_platform_caps

    caps = await resolve_platform_pg_capabilities()
    if not caps.get("ok"):
        return False
    return can_pg_user_action(authz_from_staff(staff_from_platform_caps(caps)), action)

async def platform_pg_quota_staff() -> dict:
    """Staff-shaped dict for the env PG admin, usable with ``app.services.pg_quota``.

    Bot PG tools are platform-admin-only, so unlike the web panel (which
    always threads a full ``staff`` dict through ``pg_quota``), bot handlers
    had no way to run the same max_users / data-cap pre-check. This mirrors
    the same Hybrid-Owner-aware probe used for menu/action gating so a
    limited env PasarGuard account gets a friendly Persian quota message
    from the bot too, instead of only PasarGuard's raw rejection.
    """
    from app.services.pg_access import resolve_platform_pg_capabilities, staff_from_platform_caps

    caps = await resolve_platform_pg_capabilities()
    staff = staff_from_platform_caps(caps)
    return {
        "role": "admin",
        "pg_is_owner": bool(staff.get("pg_is_owner")),
        "pg_admin_username": staff.get("pg_admin_username"),
        "pg_role_id": staff.get("pg_role_id"),
    }

async def filtered_pg_reply_keyboard(
    db_user: BotUser | None = None,
    ui: dict | None = None,
    *,
    session: AsyncSession | None = None,
    is_reseller_bot: bool = False,
    reseller_profile_id: int | None = None,
    reseller_owner_id: int | None = None,
):
    """Heal to the stable main ReplyKeyboard after PG FSM cancel/save (Option B).

    PG leaves live on the inline panel; this never swaps in submenu chrome.
    ``reseller_profile_id`` kept for call-site compatibility.
    """
    _ = reseller_profile_id
    from app.services.users import get_all_settings

    if ui is None and session is not None:
        ui = await get_all_settings(session)
    if session is not None and db_user is not None:
        from app.bot.menu_nav import build_main_reply_keyboard

        markup, _, _ = await build_main_reply_keyboard(
            session,
            db_user,
            is_reseller_bot=is_reseller_bot,
            reseller_owner_id=reseller_owner_id,
            ui=ui,
        )
        return markup
    # No session/user context — empty main-style fallback (should be rare)
    from app.bot import keyboards as kb

    return kb.persistent_reply_keyboard(ui)
