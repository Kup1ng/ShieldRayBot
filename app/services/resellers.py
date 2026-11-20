from __future__ import annotations

import json
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import (
    BotUser,
    Order,
    Payment,
    ResellerApplication,
    ResellerApplicationStatus,
    ResellerProfile,
    Role,
    UserService,
)
from app.services.chat_records import keeps_sent
from app.services.db_safe import rollback_quiet

logger = logging.getLogger(__name__)

# Single permission set for BOTH web panel and bot (must stay identical).
FEATURE_PERMS: list[tuple[str, str]] = [
    ("dashboard", "خانه / داشبورد"),
    ("plans", "پلن‌های فروش"),
    ("orders", "سفارش‌ها"),
    ("payments", "پرداخت‌ها و تأیید رسید"),
    ("payment_void", "ابطال پرداخت تأییدشده"),
    ("tickets", "پشتیبانی"),
    ("stats", "آمار"),
    ("demo_users", "مدیریت کاربران دمو"),
    ("customer_notes", "یادداشت و تگ ریسک مشتری"),
    ("customer_services", "اطلاعات و ویرایش سرویس مشتری"),
    ("shop_settings", "تنظیمات ربات فروشگاه"),
    ("campaigns", "کمپین‌های هدفمند فروشگاه"),
    ("broadcast", "پیام گروهی به مشتریان فروشگاه"),
    ("trial_users", "مشاهدهٔ کاربران تست و خریداران"),
    ("trial_users_manage", "پیام به کاربران تست"),
    ("catalog_discounts", "تخفیف و کاهش قیمت فروشگاه"),
    ("random_discounts", "تخفیف تصادفی فروشگاه"),
    ("gift_codes", "کد هدیه و کد تخفیف فروشگاه"),
    ("cashback", "کش‌بک خرید فروشگاه"),
    ("wallet_adjust", "تنظیم دستی کیف پول مشتری"),
    ("loyalty_adjust", "تغییر دستی امتیاز مشتری"),
    ("customers_block", "مسدودسازی مشتری در فروشگاه"),
    ("customers_approve", "تأیید ورود مشتریان جدید"),
    ("loyalty", "باشگاه مشتریان"),
    ("connection_status", "مشاهدهٔ وضعیت اتصال"),
    ("connection_status_manage", "مدیریت تست اتصال"),
    ("orders_purge", "حذف کامل سفارش‌ها و پرداخت‌ها"),
    ("service_cleanup", "پاکسازی خودکار سرویس‌های منقضی"),
    ("miniapp", "مینی‌اپ فروشگاه برای مشتریان"),
    ("free_checkout", "دریافت رایگان سفارش خود توسط مالک فروشگاه"),
    ("custom_service_name", "نام دلخواه سرویس هنگام خرید (اجباری)"),
]

DEFAULT_FEATURE_PERMS = "dashboard,plans,orders,payments,tickets,stats,shop_settings,campaigns,loyalty,miniapp,customer_notes,customer_services,gift_codes"


@dataclass(frozen=True, slots=True)
class FeaturePerm:
    key: str
    label: str
    default: bool


@dataclass(frozen=True, slots=True)
class FeaturePermGroup:
    title: str
    risky: bool
    perms: tuple[FeaturePerm, ...]


# Display groups for the permission switches; every FEATURE_PERMS key is in exactly one group.
# Risky money and data actions sit in their own group and are off by default.
FEATURE_PERM_LAYOUT: tuple[tuple[str, bool, tuple[str, ...]], ...] = (
    ("فروش و سفارش", False, ("dashboard", "plans", "orders", "payments", "stats", "custom_service_name")),
    ("مشتریان", False, ("tickets", "customer_notes", "customer_services", "demo_users",
                        "trial_users", "trial_users_manage", "customers_block", "customers_approve")),
    ("بازاریابی و وفاداری", False, ("campaigns", "broadcast", "catalog_discounts", "random_discounts", "gift_codes", "cashback",
                                   "loyalty")),
    ("فروشگاه و فنی", False, ("shop_settings", "miniapp", "connection_status",
                             "connection_status_manage")),
    ("عملیات حساس مالی", True, ("payment_void", "wallet_adjust", "loyalty_adjust", "orders_purge", "service_cleanup", "free_checkout")),
)


def feature_perm_groups() -> list[FeaturePermGroup]:
    """Permission switches in display groups, with the default state used when creating a plan."""
    labels = dict(FEATURE_PERMS)
    defaults = set(DEFAULT_FEATURE_PERMS.split(","))
    return [
        FeaturePermGroup(title, risky, tuple(FeaturePerm(k, labels[k], k in defaults) for k in keys))
        for title, risky, keys in FEATURE_PERM_LAYOUT
    ]

# Tabs a reseller may edit for their own shop bot
RESELLER_SETTINGS_TABS: list[tuple[str, str]] = [
    ("welcome", "خوش‌آمد و هویت"),
    ("appearance", "هویت ربات"),
    ("brand", "ظاهر و برند"),
    ("messages", "متن پیام‌ها"),
    ("buttons", "متن دکمه‌ها"),
    ("screens", "تیتر و توضیح منوها"),
    ("colors", "رنگ دکمه‌ها"),
    ("menu", "منوی ربات"),
    ("miniapp", "مینی‌اپ"),
    ("links", "لینک‌های سریع"),
    ("qr", "QR اشتراک"),
    ("limits", "قوانین و محدودیت‌ها"),
    ("guides", "آموزش اتصال"),
    ("naming", "قالب نام‌گذاری"),
    ("notifications", "هشدارها"),
    ("daily_report", "گزارش روزانه"),
    ("bot", "ربات اختصاصی"),
]

# Legacy shop-settings tabs moved to page modals
SHOP_SETTINGS_DOMAIN_REDIRECTS: dict[str, str] = {
    "payment": "/finance?tab=orders&settings=payment",
    "cleanup": "/finance?tab=orders&settings=cleanup",
    "supports": "/tickets?supports=1",
    "loyalty": "/loyalty?settings=referral",
    "forcejoin": "/shop-settings?tab=limits",
    "terms": "/shop-settings?tab=limits",
}
SHOP_SETTINGS_DOMAIN_POST_TABS = frozenset(SHOP_SETTINGS_DOMAIN_REDIRECTS.keys())


async def get_reseller_panel_base_url(session: AsyncSession) -> str:
    """Custom reseller URL → PUBLIC_BASE_URL → http://{server_ip}:{WEB_PORT}."""
    from app.services.setup_wizard import default_panel_base_url
    from app.services.users import get_setting

    custom = (await get_setting(session, "reseller_panel_base_url") or "").strip().rstrip("/")
    if custom:
        return custom
    return default_panel_base_url()


def parse_perms(raw: str | None) -> list[str]:
    if not raw:
        return []
    raw = raw.strip()
    if raw.startswith("["):
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                return [str(x).strip() for x in data if str(x).strip()]
        except Exception:
            logger.debug("parse_perms: ignored failure", exc_info=True)
    allowed = {k for k, _ in FEATURE_PERMS}
    # Map legacy bot-only keys
    legacy = {"approve_receipts": "payments"}
    out: list[str] = []
    for p in raw.replace(";", ",").split(","):
        key = legacy.get(p.strip(), p.strip())
        if key in allowed and key not in out:
            out.append(key)
    return out


def with_shop_settings(perms: list[str] | None) -> list[str]:
    """Keep a usable home surface; do not force-inject the full shop ACL.

    Empty input still expands via ``normalize_feature_perms`` → defaults.
    Intentional subsets (e.g. tickets-only) must remain subsets.
    """
    out = list(perms or [])
    if "dashboard" not in out:
        out.append("dashboard")
    return out


def join_perms(items: Iterable[str] | None) -> str:
    allowed = {k for k, _ in FEATURE_PERMS}
    return ",".join(sorted({str(x).strip() for x in (items or []) if str(x).strip() in allowed}))


def normalize_feature_perms(raw: str | None) -> str:
    perms = parse_perms(raw)
    if not perms:
        perms = parse_perms(DEFAULT_FEATURE_PERMS)
    return join_perms(with_shop_settings(perms))


def has_perm(profile: ResellerProfile | None, key: str, *, role: str | None = None) -> bool:
    """Unified permission check for web + bot (authz decision layer)."""
    from app.services.authz import shop_feature_allowed

    return shop_feature_allowed(key=key, profile=profile, role=role)


def has_bot_perm(profile: ResellerProfile | None, key: str, *, role: str | None = None) -> bool:
    """Bot menu/action check — identical to web shop ACL (``web_permissions``).

    Phase D4 Q3: ``bot_permissions`` is a mirrored DB column only; decisions
    never read it (keep writing both columns in sync).
    """
    return has_perm(profile, key, role=role)


def setup_is_complete(profile: ResellerProfile | None) -> bool:
    """Reseller may log into web when credentials are provisioned (or wizard finished)."""
    if not profile or not profile.is_active:
        return False
    return bool(profile.setup_completed_at and profile.web_username and profile.web_password_hash)


async def reseller_owns_user(session: AsyncSession, reseller_user_id: int, customer_user_id: int) -> bool:
    customer = await session.get(BotUser, customer_user_id)
    return bool(customer and customer.reseller_id == reseller_user_id)


async def reseller_can_review_payment(
    session: AsyncSession,
    reviewer: BotUser,
    payment: Payment,
) -> bool:
    """Shop staff on their bot: payments perm + tenancy.

    Platform admins on the main bot may only review platform-scoped payments
    (wallet top-ups / orders with no reseller_id) — never shop tenants' traffic.
    """
    from app.services.reseller_access import resolve_reseller_owner_id
    from app.services.users import current_shop_reseller_id

    shop_rid = current_shop_reseller_id()

    # Platform top-ups: only platform admin on main bot.
    # Shop-scoped top-ups (wallet_shop_id set): shop staff with payments perm.
    if payment.is_wallet_topup:
        topup_shop = (
            int(payment.wallet_shop_id)
            if getattr(payment, "wallet_shop_id", None)
            else None
        )
        if topup_shop is None:
            return reviewer.role == Role.ADMIN.value and shop_rid is None
        owner_id = await resolve_reseller_owner_id(
            session,
            reviewer,
            is_reseller_bot=shop_rid is not None,
            reseller_owner_id=shop_rid,
        )
        if not owner_id or int(owner_id) != int(topup_shop):
            return False
        profile = await get_reseller_profile(session, owner_id)
        return has_bot_perm(profile, "payments")

    order = None
    if payment.order_id:
        order = await session.get(Order, payment.order_id)

    # Platform admin on main bot: only non-shop orders
    if reviewer.role == Role.ADMIN.value and shop_rid is None:
        if order and order.reseller_id:
            return False
        return True

    owner_id = await resolve_reseller_owner_id(
        session,
        reviewer,
        is_reseller_bot=shop_rid is not None,
        reseller_owner_id=shop_rid,
    )
    if not owner_id:
        return False
    profile = await get_reseller_profile(session, owner_id)
    if not has_bot_perm(profile, "payments"):
        return False
    if not order or order.reseller_id != owner_id:
        return False
    return True


def _rand_password(length: int = 14) -> str:
    """Password that passes the shared strength policy."""
    from app.services.credential_policy import generate_compliant_password

    return generate_compliant_password(length)


def apply_reseller_panel_password(profile: ResellerProfile, password: str) -> None:
    """Set the shop's web panel password (the caller commits)."""
    from app.services.credential_policy import validate_password_strength
    from app.services.web_auth import hash_password

    pwd = (password or "").strip()
    if not pwd:
        raise ValueError("رمز عبور الزامی است")
    ok, err = validate_password_strength(pwd, username=profile.web_username)
    if not ok:
        raise ValueError(err)
    profile.web_password_hash = hash_password(pwd)


def _rand_username(prefix: str = "res") -> str:
    return f"{prefix}_{secrets.token_hex(3)}"


async def _unique_web_username(session: AsyncSession, prefix: str = "web") -> str:
    """Unique web panel username, never one a shop, a staff login or the Owner already uses."""
    from app.db.models import PgStaffAccess
    from app.services.web_auth import load_web_admin

    admin_u = (load_web_admin().get("username") or "").strip().lower()
    for _ in range(12):
        uname = _rand_username(prefix)
        if admin_u and uname == admin_u:
            continue
        clash = await session.execute(
            select(ResellerProfile).where(ResellerProfile.web_username == uname)
        )
        if clash.scalar_one_or_none() is not None:
            continue
        clash_staff = await session.execute(
            select(PgStaffAccess).where(PgStaffAccess.web_username == uname)
        )
        if clash_staff.scalar_one_or_none() is not None:
            continue
        return uname
    return f"{prefix}_{secrets.token_hex(6)}"


async def get_reseller_profile(session: AsyncSession, user_id: int) -> ResellerProfile | None:
    result = await session.execute(select(ResellerProfile).where(ResellerProfile.user_id == user_id))
    return result.scalar_one_or_none()


async def make_reseller(
    session: AsyncSession,
    user: BotUser,
    *,
    can_approve_receipts: bool = False,
    web_username: str | None = None,
    web_password_hash: str | None = None,
    web_permissions: str | None = None,
    bot_permissions: str | None = None,
    issue_setup_token: bool = False,
) -> ResellerProfile:
    user.role = Role.RESELLER.value
    result = await session.execute(
        select(ResellerProfile).where(ResellerProfile.user_id == user.id)
    )
    profile = result.scalar_one_or_none()
    # Force web/bot permissions identical
    perms = normalize_feature_perms(web_permissions or bot_permissions)
    if can_approve_receipts and "payments" not in parse_perms(perms):
        perms = join_perms(parse_perms(perms) + ["payments"])
    approve = "payments" in parse_perms(perms)

    if profile:
        profile.can_approve_receipts = approve
        if web_username:
            profile.web_username = web_username
        if web_password_hash:
            profile.web_password_hash = web_password_hash
        profile.web_permissions = perms
        profile.bot_permissions = perms
        profile.is_active = True
    else:
        profile = ResellerProfile(
            user_id=user.id,
            can_approve_receipts=approve,
            web_username=web_username,
            web_password_hash=web_password_hash,
            web_permissions=perms,
            bot_permissions=perms,
        )
        session.add(profile)

    if issue_setup_token:
        # Legacy flag: web credentials unlock the panel; bot token is set in web dashboard.
        # Do not mint one-time /rsetup links anymore.
        has_web = bool(
            (web_username or profile.web_username)
            and (web_password_hash or profile.web_password_hash)
        )
        if has_web:
            profile.setup_completed_at = datetime.now(timezone.utc)
            profile.setup_token = None
            profile.setup_token_expires = None
        else:
            profile.setup_completed_at = None
    elif profile.web_username and profile.web_password_hash and not profile.setup_completed_at:
        profile.setup_completed_at = datetime.now(timezone.utc)
        profile.setup_token = None
        profile.setup_token_expires = None

    await session.flush()
    from app.services.org_principals import bind_reseller_profile_principal

    # Fresh install: map this shop to its depth-1 Principal now (idempotent).
    await bind_reseller_profile_principal(session, profile)
    await session.commit()
    await session.refresh(profile)
    return profile


ALREADY_RESELLER = "این کاربر از قبل نماینده فعال دارد"
APPLICATION_NOTE_MAX = 500


async def create_application(
    session: AsyncSession,
    *,
    user: BotUser,
    note: str | None = None,
) -> ResellerApplication:
    """Record a reseller application for the owner to approve or reject.

    One open application per user: a second one is refused until the first is decided.
    """
    if user.role == Role.RESELLER.value:
        raise ValueError("شما هم‌اکنون نماینده هستید")
    if user.role == Role.ADMIN.value:
        raise ValueError("ادمین نیاز به درخواست نمایندگی ندارد")
    existing = await session.scalar(
        select(ResellerApplication.id).where(
            ResellerApplication.user_id == user.id,
            ResellerApplication.status == ResellerApplicationStatus.AWAITING_APPROVAL.value,
        ).limit(1)
    )
    if existing is not None:
        raise ValueError("یک درخواست باز دارید؛ تا رسیدگی صبر کنید")
    text = (note or "").strip()[:APPLICATION_NOTE_MAX] or None
    app = ResellerApplication(
        user_id=user.id,
        note=text,
        status=ResellerApplicationStatus.AWAITING_APPROVAL.value,
    )
    session.add(app)
    await session.commit()
    await session.refresh(app)
    return app


async def get_application(session: AsyncSession, app_id: int) -> ResellerApplication | None:
    result = await session.execute(
        select(ResellerApplication)
        .options(selectinload(ResellerApplication.user))
        .where(ResellerApplication.id == app_id)
    )
    return result.scalar_one_or_none()


async def list_applications(
    session: AsyncSession,
    *,
    status: str | None = None,
    statuses: list[str] | tuple[str, ...] | None = None,
    limit: int = 100,
) -> list[ResellerApplication]:
    q = (
        select(ResellerApplication)
        .options(selectinload(ResellerApplication.user))
        .order_by(ResellerApplication.id.desc())
        .limit(limit)
    )
    if statuses:
        q = q.where(ResellerApplication.status.in_(list(statuses)))
    elif status:
        q = q.where(ResellerApplication.status == status)
    result = await session.execute(q)
    return list(result.scalars().all())


async def list_open_applications(
    session: AsyncSession, *, limit: int = 100
) -> list[ResellerApplication]:
    """Applications waiting for the owner's decision."""
    return await list_applications(
        session,
        status=ResellerApplicationStatus.AWAITING_APPROVAL.value,
        limit=limit,
    )


async def provision_reseller(
    session: AsyncSession,
    *,
    user: BotUser,
    can_approve_receipts: bool | None = None,
    web_permissions: str | None = None,
    bot_permissions: str | None = None,
    create_web_access: bool | None = None,
    panel_base_url: str = "",
    reuse_existing: bool = False,
) -> dict:
    """Make ``user`` a reseller: a shop profile and, by default, a web panel login.

    Manual grant paths keep ``reuse_existing=False`` so an already-active shop raises
    instead of silently returning without secrets. Approve retries pass ``True``.
    """
    from app.services.web_auth import hash_password

    perms = normalize_feature_perms(web_permissions or bot_permissions)
    if can_approve_receipts and "payments" not in parse_perms(perms):
        perms = join_perms(parse_perms(perms) + ["payments"])
    approve = "payments" in parse_perms(perms)
    do_web = True if create_web_access is None else bool(create_web_access)
    base = (panel_base_url or "").rstrip("/") or await get_reseller_panel_base_url(session)

    existing = await get_reseller_profile(session, int(user.id))
    if existing is not None and existing.is_active:
        if not reuse_existing:
            raise ValueError(ALREADY_RESELLER)
        return {
            "profile": existing,
            "web_username": existing.web_username,
            "web_password": None,
            "panel_url": base,
            "permissions": existing.web_permissions or perms,
            "already_provisioned": True,
        }

    web_username = None
    web_password = None
    web_hash = None
    if do_web:
        web_username = await _unique_web_username(session, "shop")
        web_password = _rand_password(14)
        web_hash = hash_password(web_password)

    profile = await make_reseller(
        session,
        user,
        can_approve_receipts=approve,
        web_username=web_username,
        web_password_hash=web_hash,
        web_permissions=perms,
        bot_permissions=perms,
        issue_setup_token=True,
    )
    return {
        "profile": profile,
        "web_username": web_username,
        "web_password": web_password,
        "panel_url": base,
        "permissions": perms,
    }


def format_credentials_message(creds: dict) -> str:
    """Short, sectioned delivery of the web panel credentials (no one-time bot setup link)."""
    from app.services.formatting import copyable

    lines: list[str] = ["✅ <b>نمایندگی فعال شد</b>", "", "🌐 <b>وب‌پنل ربات</b>", ""]
    panel = (creds.get("panel_url") or "").strip().rstrip("/")
    if panel:
        lines += [f"آدرس:\n{copyable(panel)}", ""]
    else:
        lines += ["آدرس هنوز تنظیم نشده — از ادمین بپرسید.", ""]
    if creds.get("web_username") and creds.get("web_password"):
        lines += [
            f"👤 نام کاربری:\n{copyable(creds['web_username'])}",
            "",
            f"🔑 رمز:\n{copyable(creds['web_password'])}",
            "",
            "💡 رمز را عوض کنید و در جای امن نگه دارید.",
            "",
        ]
    lines.append("از داشبورد وب‌پنل می‌توانید ربات اختصاصی فروشگاه را تنظیم کنید.")
    return "\n".join(lines)


async def format_reseller_access_card(session: AsyncSession, profile) -> str:
    """Non-secret access info for a reseller on the main bot (no plaintext passwords)."""
    from app.services.formatting import copyable, format_message, info_block, kv_line

    panel = (await get_reseller_panel_base_url(session)).rstrip("/")
    lines = [
        "مدیریت فروشگاه فقط از وب‌پنل و ربات اختصاصی خودتان انجام می‌شود.",
        "در ربات اصلی ادمین، پنل عملیاتی نماینده وجود ندارد.",
        "",
    ]
    web_u = (profile.web_username or "").strip()
    login_url = f"{panel}/login" if panel else ""
    block = [
        kv_line("🌐", "وب‌پنل", copyable(login_url) if login_url else "—"),
        kv_line("👤", "نام کاربری وب", copyable(web_u) if web_u else "—"),
    ]
    if profile.bot_username:
        block.append(kv_line("🤖", "ربات اختصاصی", copyable(f"@{profile.bot_username}")))
    else:
        block.append(
            kv_line("🤖", "ربات اختصاصی", "هنوز ثبت نشده — از وب‌پنل توکن را تنظیم کنید")
        )
    lines.append(info_block(block))
    lines.append("")
    lines.append(
        "رمز ورود فقط یک‌بار هنگام فعال‌سازی ارسال شده؛ در صورت فراموشی از ادمین بخواهید بازنشانی کند."
    )
    return format_message("🔐 اطلاعات نمایندگی", "\n".join(lines))


async def complete_reseller_setup(
    session: AsyncSession,
    profile: ResellerProfile,
    *,
    web_username: str | None = None,
    password_hash: str | None = None,
    bot_token: str | None = None,
    bot_username: str | None = None,
    bot_telegram_id: int | None = None,
    bot_only: bool = False,
) -> ResellerProfile:
    """Finalize setup wizard. bot_only=True updates bot token when web creds already exist."""
    if not bot_only:
        from app.services.web_auth import load_web_admin, validate_web_username

        cleaned, uerr = validate_web_username(web_username or "", lowercase=True)
        if uerr:
            raise ValueError(uerr)
        uname = cleaned
        admin_u = (load_web_admin().get("username") or "").strip().lower()
        if uname == admin_u:
            raise ValueError("این نام کاربری برای ادمین اصلی پنل رزرو است")
        clash = await session.execute(
            select(ResellerProfile).where(
                ResellerProfile.web_username == uname,
                ResellerProfile.id != profile.id,
            )
        )
        if clash.scalar_one_or_none():
            raise ValueError("این نام کاربری قبلاً گرفته شده")
        from app.db.models import PgStaffAccess

        clash_staff = await session.execute(
            select(PgStaffAccess).where(PgStaffAccess.web_username == uname)
        )
        if clash_staff.scalar_one_or_none():
            raise ValueError("این نام کاربری قبلاً برای دسترسی وب ادمین پاسارگارد گرفته شده")
        if not password_hash:
            raise ValueError("رمز عبور الزامی است")
        profile.web_username = uname
        profile.web_password_hash = password_hash

    if bot_token:
        token = bot_token.strip()
        from app.config import get_settings

        main_token = (get_settings().bot_token or "").strip()
        if main_token and token == main_token:
            raise ValueError("نمی‌توانید توکن ربات اصلی ادمین را ثبت کنید — ربات اختصاصی بسازید")
        from app.services.secret_box import hash_bot_token, seal_bot_token

        token_hash = hash_bot_token(token)
        clash_bot = await session.execute(
            select(ResellerProfile).where(
                ResellerProfile.bot_token_hash == token_hash,
                ResellerProfile.id != profile.id,
            )
        )
        if clash_bot.scalar_one_or_none():
            raise ValueError("این توکن ربات قبلاً برای نماینده دیگری ثبت شده")
        # Legacy plaintext clash (pre-encryption rows) — still block reuse
        clash_plain = await session.execute(
            select(ResellerProfile).where(
                ResellerProfile.bot_token == token,
                ResellerProfile.id != profile.id,
            )
        )
        if clash_plain.scalar_one_or_none():
            raise ValueError("این توکن ربات قبلاً برای نماینده دیگری ثبت شده")
        sealed = seal_bot_token(token)
        if not sealed:
            raise ValueError("رمزنگاری توکن ربات ناموفق بود — WEB_SECRET را بررسی کنید")
        profile.bot_token = sealed
        profile.bot_token_hash = token_hash
        profile.bot_username = (bot_username or "").lstrip("@") or None
        if bot_telegram_id:
            profile.bot_telegram_id = int(bot_telegram_id)
    elif not bot_only:
        raise ValueError("توکن ربات الزامی است")

    profile.setup_token = None
    profile.setup_token_expires = None
    profile.setup_completed_at = datetime.now(timezone.utc)
    profile.web_permissions = normalize_feature_perms(profile.web_permissions)
    profile.bot_permissions = profile.web_permissions
    profile.can_approve_receipts = "payments" in parse_perms(profile.web_permissions)
    await session.commit()
    await session.refresh(profile)
    try:
        await seed_reseller_shop_settings(session, int(profile.user_id))
    except Exception:
        logger.debug("complete_reseller_setup: ignored failure", exc_info=True)
    try:
        from app.services.reseller_bots import clear_reseller_token_cache

        clear_reseller_token_cache()
    except Exception:
        logger.debug("complete_reseller_setup: ignored failure", exc_info=True)
    return profile


async def seed_reseller_shop_settings(session: AsyncSession, reseller_user_id: int) -> None:
    """Seed isolated shop settings from code defaults (never live platform Setting)."""
    from app.db.models import ResellerSetting
    from app.services.users import DEFAULT_SETTINGS

    rid = int(reseller_user_id)
    existing = {
        row[0]
        for row in (
            await session.execute(
                select(ResellerSetting.key).where(ResellerSetting.reseller_user_id == rid)
            )
        ).all()
    }
    # Seed UX-critical keys so shops start independent of platform live values
    seed_keys = (
        "menu_layout",
        "menu_order",
        "shop_title",
        "welcome_text",
        "pay_card_enabled",
        "pay_gateway_enabled",
        "pay_psp_enabled",
        "pay_bbc_enabled",
        "pay_card_auto_enabled",
        "pay_crypto_enabled",
        "pay_wallet_enabled",
        "force_join_enabled",
        "force_join_channel",
        "force_join_msg",
        "btn_force_join",
        "btn_force_join_check",
        "trial_require_contact",
        "purchase_require_contact",
        "trial_require_iran_phone",
        "receipt_dup_policy",
        "connection_guides",
        "btn_guides",
        "btn_guide_open_link",
        "btn_style_guides",
        "referral_required",
        "referral_required_text",
        "terms_entry_enabled",
        "terms_entry_text",
        "terms_entry_btn",
        "btn_style_terms_entry",
        "terms_entry_reaccept",
        "terms_buy_user_enabled",
        "terms_buy_user_text",
        "terms_buy_user_btn",
        "btn_style_terms_buy_user",
        "terms_buy_user_reaccept",
        "terms_buy_reseller_enabled",
        "terms_buy_reseller_text",
        "terms_buy_reseller_btn",
        "btn_style_terms_buy_reseller",
        "terms_buy_reseller_reaccept",
        "notify_new_ticket",
        "notify_service_cancellation",
        "show_miniapp",
        "admin_daily_report_enabled",
        "admin_daily_report_hour",
        "admin_daily_report_template",
        "admin_daily_report_metrics",
        "subordinate_report_enabled",
        "subordinate_report_last",
    )
    added = False
    for key in seed_keys:
        if key in existing:
            continue
        if key == "menu_order":
            # Shop-safe order: never seed platform miniapp / reseller_apply
            value = "shop,services,wallet,support,loyalty"
        elif key == "show_miniapp":
            value = "0"
        elif key == "admin_daily_report_enabled":
            # Shops opt in — do not spam by default.
            value = "0"
        elif key == "subordinate_report_enabled":
            # L1 shops opt in for L2 digests.
            value = "0"
        elif key == "subordinate_report_last":
            value = ""
        elif key not in DEFAULT_SETTINGS:
            continue
        else:
            value = str(DEFAULT_SETTINGS[key])
        session.add(
            ResellerSetting(
                reseller_user_id=rid,
                key=key,
                value=value,
            )
        )
        added = True
    if added:
        await session.commit()
        try:
            from app.services.users import clear_settings_cache

            clear_settings_cache(rid)
        except Exception:
            logger.debug("seed_reseller_shop_settings: ignored failure", exc_info=True)


def _synthetic_telegram_id(pg_username: str, *, salt: int = 0) -> int:
    """Stable negative Telegram id for shop owners linked to an existing PG admin.

    Uses CRC32 for backward-compatible ids. Optional *salt* disambiguates rare
    collisions without reshuffling existing mappings (salt=0 preserves legacy).

    Phase D4: these ids are internal — ``is_synthetic_telegram_id`` / notify
    paths must not treat them as real Telegram users.
    """
    import hashlib
    import zlib

    key = (pg_username or "").strip().lower()
    if salt:
        # Disambiguation path only — never used for first mapping of a username
        digest = hashlib.sha256(f"{key}:{salt}".encode("utf-8")).digest()
        h = int.from_bytes(digest[:8], "big")
        return -2_100_000_000_000_000 - (h % 900_000_000_000)
    h = zlib.crc32(key.encode("utf-8")) & 0xFFFFFFFF
    return -2_100_000_000_000_000 - (h % 900_000_000_000)


async def _unique_referral(session: AsyncSession) -> str:
    from app.services.users import _referral_code

    for _ in range(20):
        code = _referral_code()
        exists = (
            await session.execute(select(BotUser).where(BotUser.referral_code == code))
        ).scalar_one_or_none()
        if not exists:
            return code
    return _referral_code() + secrets.token_hex(2).upper()


async def _synthetic_id_taken_by_other(session: AsyncSession, user: BotUser, pg_username: str) -> bool:
    """True when ``user`` already stands for a different panel admin (a rare CRC32 collision)."""
    from app.db.models import OrgPrincipal

    linked = await session.scalar(
        select(OrgPrincipal.pg_username).where(OrgPrincipal.bot_user_id == int(user.id)).limit(1)
    )
    other = (linked or "").strip().lower()
    return bool(other) and other != (pg_username or "").strip().lower()


async def get_or_create_pg_linked_bot_user(
    session: AsyncSession, pg_username: str
) -> BotUser:
    """BotUser that owns the shop profile of a principal's PasarGuard identity."""
    tg_id = _synthetic_telegram_id(pg_username)
    user = (
        await session.execute(select(BotUser).where(BotUser.telegram_id == tg_id))
    ).scalar_one_or_none()
    if user is not None and not await _synthetic_id_taken_by_other(session, user, pg_username):
        return user
    if user is not None:
        for salt in range(1, 32):
            cand = _synthetic_telegram_id(pg_username, salt=salt)
            clash = (
                await session.execute(select(BotUser).where(BotUser.telegram_id == cand))
            ).scalar_one_or_none()
            if clash is None:
                tg_id = cand
                break
        else:
            raise RuntimeError("امکان تخصیص شناسه پایدار برای ادمین پاسارگارد نیست")

    user = BotUser(
        telegram_id=tg_id,
        username=None,
        full_name=f"PG admin {pg_username}",
        role=Role.RESELLER.value,
        referral_code=await _unique_referral(session),
    )
    session.add(user)
    await session.flush()
    return user


def bot_needs_setup(profile: ResellerProfile | None) -> bool:
    """True when reseller/shop owner has web access but no dedicated Telegram bot yet."""
    if not profile or not profile.is_active:
        return False
    return not bool((profile.bot_token or "").strip())


APP_ALREADY_DONE = "این درخواست قبلاً تأیید شده است"
APP_NOT_APPROVABLE = "این درخواست قابل تأیید نیست"


async def _claim_application(
    session: AsyncSession, app_id: int, *, to_status: str, reviewer_tg: int | None, admin_note: str | None
) -> None:
    """Move an open application to ``to_status`` once; a second decision is refused."""
    values: dict[str, object] = {
        "status": to_status,
        "reviewed_by": reviewer_tg,
        "updated_at": datetime.now(timezone.utc),
    }
    if admin_note:
        values["admin_note"] = admin_note
    claimed = await session.execute(
        update(ResellerApplication)
        .where(
            ResellerApplication.id == int(app_id),
            ResellerApplication.status == ResellerApplicationStatus.AWAITING_APPROVAL.value,
        )
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount == 1:
        return
    current = await session.scalar(
        select(ResellerApplication.status).where(ResellerApplication.id == int(app_id))
    )
    await session.rollback()
    if current == ResellerApplicationStatus.APPROVED.value:
        raise ValueError(APP_ALREADY_DONE)
    raise ValueError(APP_NOT_APPROVABLE)


async def approve_application(
    session: AsyncSession,
    app: ResellerApplication,
    *,
    reviewer_tg: int | None,
    panel_base_url: str = "",
    admin_note: str | None = None,
) -> dict:
    """Approve once: claim the application, then create the shop profile and web login.

    The claim and the profile commit together, so a second approve finds the application
    already approved and the unique ``reseller_profiles.user_id`` keeps one profile per user.
    """
    app_id = int(app.id)
    user = await session.get(BotUser, app.user_id)
    if user is None:
        raise ValueError("کاربر یافت نشد")
    await _claim_application(
        session,
        app_id,
        to_status=ResellerApplicationStatus.APPROVED.value,
        reviewer_tg=reviewer_tg,
        admin_note=admin_note,
    )
    try:
        return await provision_reseller(
            session, user=user, panel_base_url=panel_base_url, reuse_existing=True,
        )
    except Exception:
        # Nothing was committed: the application stays open for another try.
        await rollback_quiet(session)
        raise


async def reject_application(
    session: AsyncSession,
    app: ResellerApplication,
    *,
    reviewer_tg: int | None,
    admin_note: str | None = None,
) -> None:
    await _claim_application(
        session,
        int(app.id),
        to_status=ResellerApplicationStatus.REJECTED.value,
        reviewer_tg=reviewer_tg,
        admin_note=admin_note,
    )
    await session.commit()


async def revoke_reseller(
    session: AsyncSession,
    user_id: int,
    *,
    commit: bool = True,
    reason: str | None = None,
) -> dict:
    """Remove reseller profile, unlink customers, demote role to user.

    Does not delete the BotUser row and never calls the panel: the shop's services stay on the
    main admin and move to the platform with its customers.
    """
    return await _revoke_reseller_tree(session, user_id, seen=set(), commit=commit, reason=reason)


async def _revoke_reseller_tree(
    session: AsyncSession,
    user_id: int,
    *,
    seen: set[int],
    commit: bool,
    reason: str | None,
) -> dict:
    """Revoke one shop and, recursively, the shops under it.

    Before deleting ``ResellerProfile``, purges the linked OrgPrincipal tree
    (children, web identities, provisions, owner_principal_id refs) so the
    ``org_principals.reseller_profile_id`` FK cannot block the delete.
    Descendant shop profiles are revoked recursively (no remount as L1).
    """
    user = await session.get(BotUser, user_id)
    if not user:
        raise ValueError("کاربر یافت نشد")
    profile = await get_reseller_profile(session, user_id)
    if not profile:
        raise ValueError("این کاربر نماینده نیست")

    profile_id = int(profile.id)
    if profile_id in seen:
        return {"user_id": user_id, "telegram_id": user.telegram_id, "reason": (reason or "").strip() or None}
    seen.add(profile_id)

    # OrgPrincipal.reseller_profile_id FK — purge tree before profile delete.
    from app.services.org_principals import purge_principal_for_reseller_profile

    purge_info = await purge_principal_for_reseller_profile(session, profile_id)

    # Cascade: child shops under this principal must not remount as L1.
    for child_profile_id in purge_info.detached_reseller_profile_ids:
        if int(child_profile_id) == profile_id or int(child_profile_id) in seen:
            continue
        child_profile = await session.get(ResellerProfile, int(child_profile_id))
        if child_profile is None:
            continue
        child_uid = int(getattr(child_profile, "user_id", 0) or 0)
        if child_uid <= 0 or child_uid == int(user_id):
            continue
        try:
            await _revoke_reseller_tree(session, child_uid, seen=seen, commit=False, reason=reason)
        except ValueError:
            # Profile may already be gone / not a reseller — continue.
            logger.debug("revoke_reseller: sub-shop %s already gone", child_uid, exc_info=True)

    await session.execute(
        update(BotUser).where(BotUser.reseller_id == user_id).values(reseller_id=None)
    )
    await session.execute(
        update(Order).where(Order.reseller_id == user_id).values(reseller_id=None)
    )
    # The services the shop sold follow its customers and orders to the platform.
    await session.execute(update(UserService).where(UserService.shop_id == user_id).values(shop_id=None))
    from app.db.models import Ticket

    await session.execute(
        update(Ticket).where(Ticket.reseller_id == user_id).values(reseller_id=None)
    )

    await session.delete(profile)
    if user.role == Role.RESELLER.value:
        user.role = Role.USER.value

    if commit:
        await session.commit()
        await session.refresh(user)

    try:
        from app.services.reseller_bots import get_reseller_bot_manager

        mgr = get_reseller_bot_manager()
        if mgr:
            await mgr.stop_reseller(profile_id)
    except Exception:
        logger.debug("revoke_reseller: ignored failure", exc_info=True)

    return {"user_id": user_id, "telegram_id": user.telegram_id, "reason": (reason or "").strip() or None}


def format_revoke_message(reason: str) -> str:
    """Notify former reseller that their agency access was removed."""
    from app.services.notifications import format_account_edit_subject

    return format_account_edit_subject(event="reseller_revoke", reason=reason)


@keeps_sent
async def notify_reseller_revoked(
    telegram_id: int,
    reason: str,
    *,
    session: AsyncSession | None = None,
    user: BotUser | None = None,
    actor: str | None = None,
) -> bool:
    """Best-effort Telegram notice after revoke. Returns True if subject was notified.

    Never raises — callers (web delete / demote) must not turn notify failures into HTTP 500.
    """
    from app.services.notifications import (
        format_account_edit_subject,
        notify_account_edit,
    )

    try:
        if session is not None and user is not None:
            result = await notify_account_edit(
                session,
                user=user,
                event="reseller_revoke",
                reason=reason,
                new_role=Role.USER.value,
                old_role=Role.RESELLER.value,
                actor=actor,
                notify_subject=True,
            )
            return bool(result.get("subject"))

        # Legacy path (telegram_id only) — subject message, no admin mirror
        tid = int(telegram_id or 0)
        if tid <= 0:
            return False
        from app.bot import create_bot

        bot = create_bot()
        try:
            await bot.send_message(
                tid,
                format_account_edit_subject(event="reseller_revoke", reason=reason),
                parse_mode="HTML",
            )
            return True
        finally:
            await bot.session.close()
    except Exception:
        logger.exception(
            "notify_reseller_revoked failed telegram_id=%s", telegram_id
        )
        return False
