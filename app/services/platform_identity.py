"""Thin cross-channel identity helpers (no ACL widening).

Web Owner credentials (``data/web_admin.json``) and Telegram platform admin
(``ADMIN_IDS`` / ``BotUser.role=admin``) are **independent** stores. Matching
them is an ops concern, not automatic linking.

Shop ACL for resellers is unified via ``authz`` / ``web_permissions``.
``bot_permissions`` remains a write-only mirror.

PasarGuard management on Bot stays platform-admin-only. See
``docs/PHASE_D4_IDENTITY_MATRIX.md``.
"""

from __future__ import annotations

from typing import Any, Collection, Iterable


def is_web_platform_admin(staff: dict | None) -> bool:
    """True when the Web session role string is ``admin`` (legacy shop label).

    Identity label only — does **not** grant platform-catalog or cross-tenant
    authority. Shop/tenant security paths use ``shop_scope.is_platform_admin``
    → ``is_explicit_owner_staff``.
    """
    if not staff:
        return False
    return (staff.get("role") or "").strip() == "admin"


def is_explicit_owner_staff(staff: dict | None) -> bool:
    """True only for the Owner: an admin session the server marked ``web_owner``.

    ``role=admin`` alone is insufficient. The marker is attached server-side
    only after the web-admin credential check (web) or the ``ADMIN_IDS`` check on
    the main bot (Telegram). ``require_staff`` derives it again on every request
    from the checked admin cookie and strips it from shop sessions, so a cookie
    value is never what grants it.
    """
    if not staff:
        return False
    return (staff.get("role") or "").strip() == "admin" and staff.get("web_owner") is True


def is_bot_platform_admin(
    user: Any | None,
    *,
    admin_ids: Collection[int] | None = None,
) -> bool:
    """True when the Telegram user is a platform admin (role or ADMIN_IDS).

    Does **not** consult ``web_admin.json``. Pass ``admin_ids`` from settings
    (or omit to load settings) — thin helper only; behavior matches C4.
    """
    if user is None:
        return False
    role = getattr(user, "role", None)
    if role == "admin":
        return True
    try:
        tid = int(getattr(user, "telegram_id", 0) or 0)
    except (TypeError, ValueError):
        return False
    if tid <= 0:
        return False
    ids = admin_ids
    if ids is None:
        from app.config import get_settings

        ids = get_settings().admin_ids
    return tid in set(ids or ())


def is_bot_owner(
    user: Any | None,
    *,
    is_reseller_bot: bool = False,
    admin_ids: Collection[int] | None = None,
) -> bool:
    """True when the Telegram user is the Owner of the main bot.

    Shop bots never have an Owner. A sticky ``BotUser.role=admin`` alone is not
    enough: the Telegram id must be in ``ADMIN_IDS``.
    """
    if is_reseller_bot or user is None:
        return False
    try:
        tid = int(getattr(user, "telegram_id", 0) or 0)
    except (TypeError, ValueError):
        return False
    if tid <= 0:
        return False
    ids = admin_ids
    if ids is None:
        from app.config import get_settings

        ids = get_settings().admin_ids
    return tid in set(ids or ())


def bot_owner_staff(user: Any) -> dict[str, Any]:
    """Web-shaped staff dict for the main-bot Owner (callers check ``is_bot_owner`` first)."""
    staff: dict[str, Any] = {
        "role": "admin",
        "web_owner": True,
        "username": getattr(user, "username", None) or str(getattr(user, "telegram_id", "") or "owner"),
    }
    try:
        staff["bot_user_id"] = int(user.id)
    except (AttributeError, TypeError, ValueError):
        pass
    return staff


def is_synthetic_telegram_id(telegram_id: int | None) -> bool:
    """True for missing or non-positive Telegram ids (internal / provisioned)."""
    try:
        return int(telegram_id or 0) <= 0
    except (TypeError, ValueError):
        return True


def deliverable_telegram_id(telegram_id: int | None) -> int | None:
    """Return a positive Telegram chat id, or None for synthetic/invalid."""
    if is_synthetic_telegram_id(telegram_id):
        return None
    return int(telegram_id)  # type: ignore[arg-type]


def identity_help_fa(role: str | None) -> dict[str, Any]:
    """In-product identity guidance (Q4) keyed by web session role."""
    r = (role or "").strip()
    if r == "admin":
        return {
            "title": "هویت ادمین وب و تلگرام",
            "lines": [
                "ورود وب‌پنل از حساب ادمین وب است؛ ابزارهای ادمین در تلگرام از شناسه‌های ادمین ربات (ADMIN_IDS) — این دو به‌صورت خودکار یکی نیستند.",
                "چک‌لیست مالک: ۱) ورود وب با حساب ادمین وب ۲) همان انسان در ADMIN_IDS تلگرام ۳) منوی مالک فقط برای ورود وب مالک یا شناسه‌های ADMIN_IDS در ربات اصلی دیده می‌شود.",
                "مدیریت پاسارگارد در ربات فقط برای ادمین اصلی است. نمایندگان را از وب‌پنل مدیریت می‌کنید.",
                "فروشگاه نماینده در وب و ربات از یک مجموعه دسترسی مشترک استفاده می‌کند.",
                "رمز ورود وب‌پنل با رمز اتصال پاسارگارد (در تنظیمات سرور) یکی نیست مگر خودتان عمداً یکی کنید.",
            ],
        }
    if r == "reseller":
        return {
            "title": "نماینده — وب و ربات",
            "lines": [
                "دسترسی فروشگاه در وب‌پنل و ربات فروشگاه یکی است (همان مجوزهای ذخیره‌شده).",
                "کاربران و منابع پاسارگارد را در پنل پاسارگارد خودتان مدیریت کنید؛ ربات فروشگاه ابزارهای پاسارگارد ادمین اصلی را ندارد.",
                "اگر به ادمین پاسارگارد وصل هستید، نام کاربری وب باید همان نام پاسارگارد بماند.",
            ],
        }
    return {
        "title": "هویت حساب",
        "lines": [
            "نقش حساب شما برای این صفحه مشخص نیست — در صورت مشکل با ادمین اصلی تماس بگیرید.",
        ],
    }


def feature_perm_keys(feature_perms: Iterable[tuple[str, str]] | None = None) -> frozenset[str]:
    """Stable set of shop feature keys (for contract tests / menu parity)."""
    if feature_perms is None:
        from app.services.resellers import FEATURE_PERMS

        feature_perms = FEATURE_PERMS
    return frozenset(k for k, _ in feature_perms)
