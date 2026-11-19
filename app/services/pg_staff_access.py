"""Grant / manage web-panel access for existing PasarGuard admins.

A PasarGuard admin may already reach this web panel via several channels.
Only one login path is allowed per PG admin username:

1. Owner credentials (web_admin.json) — reserved usernames only
2. ResellerProfile linked by ``pg_admin_username`` (shop + PG ACL)
3. PgStaffAccess row (PG ACL only)

Creating a new staff grant must fail when any of these already apply.
"""

from __future__ import annotations

import time
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import PgStaffAccess, ResellerProfile
from app.services.pg_read_resilience import READ_COOLDOWN_SEC
import logging

logger = logging.getLogger(__name__)

# Shown on login / session kick when PG admin is disabled or removed.
PG_ACCESS_DENIED_MSG = (
    "دسترسی وب‌پنل برای شما فعال نیست. با ادمین اصلی تماس بگیرید."
)
# Phase 1F M3 — PG identity/authorization cannot be resolved safely.
PG_UNAVAILABLE_MSG = (
    "ارتباط با پاسارگارد برقرار نیست — تا برقراری ارتباط، ورود/دسترسی مسدود است."
)

PgAdminGate = Literal["ok", "disabled", "missing", "unreachable"]


def classify_pg_admin_dict(admin: dict | None) -> Literal["ok", "disabled", "missing"]:
    """Map a PasarGuard admin payload to a gate state.

    - ``missing``: admin fully deleted from PasarGuard
    - ``disabled``: deactivated / inactive — block login, keep web credentials
    - ``ok``: active, or merely limited / quota-exhausted / expired (keep account)
    """
    if not isinstance(admin, dict) or not admin:
        return "missing"
    if admin.get("enabled") is False or admin.get("is_disabled") is True:
        return "disabled"
    if admin.get("is_active") is False:
        return "disabled"
    status = str(admin.get("status") or "").strip().lower()
    if status in {"disabled", "inactive", "deleted", "banned"}:
        return "disabled"
    # limited / expired / on_hold / quota exhausted → keep web account & allow login
    return "ok"


async def fetch_pg_admin_gate(pg_username: str) -> tuple[PgAdminGate, dict | None]:
    """Live-check PasarGuard for this admin. Network errors → ``unreachable``.

    Uses ``get_admin_gate`` (not the plain ``get_admin``) because the latter
    swallows every lookup exception internally and returns ``None`` both when
    the admin was genuinely deleted (404) and when PasarGuard was merely
    unreachable (timeout/5xx) — which used to make a temporary PasarGuard
    outage permanently revoke a legitimate pg_staff web account.
    """
    uname = _norm_pg(pg_username)
    if not uname:
        return "missing", None
    from app.services.pasarguard import get_pg

    try:
        network_gate, admin = await get_pg().get_admin_gate(uname)
    except Exception:
        return "unreachable", None
    if network_gate == "unreachable":
        return "unreachable", None
    if network_gate == "missing":
        return "missing", None
    return classify_pg_admin_dict(admin), admin


# Short TTL cache so every authenticated HTML request does not hit PasarGuard.
_PG_GATE_CACHE: dict[str, tuple[float, tuple[bool, str | None]]] = {}
_PG_GATE_TTL_SEC = 45.0
_PG_GATE_UNAVAILABLE_TTL_SEC = READ_COOLDOWN_SEC
# A transient outage does not log out an account PasarGuard confirmed within
# this window; it never applies to a deleted or denied admin.
GATE_OUTAGE_GRACE_SEC = 300.0
_PG_GATE_MAX_ENTRIES = 512
_PG_GATE_LAST_OK: dict[str, float] = {}


def is_outage_denial(message: str | None) -> bool:
    """True when access was refused only because PasarGuard could not be reached."""
    return message == PG_UNAVAILABLE_MSG


def login_denial(message: str | None) -> tuple[int, bool]:
    """HTTP status for a refused login after a correct password, and whether it counts toward lockout.

    An outage is not the user's fault: it must not lock out a correct password.
    """
    if is_outage_denial(message):
        return 503, False
    return 403, True


def _remember(store: dict, uname: str, value) -> None:
    store[uname] = value
    if len(store) > _PG_GATE_MAX_ENTRIES:
        def age(item):
            entry = item[1]
            return entry[0] if isinstance(entry, tuple) else entry

        for key, _ in sorted(store.items(), key=age)[:128]:
            store.pop(key, None)


async def enforce_pg_admin_web_gate(
    session: AsyncSession,
    pg_username: str,
    *,
    revoke_if_missing: bool = True,
) -> tuple[bool, str | None]:
    """Return ``(allowed, error_message)``.

    When the PG admin was fully deleted, revoke ``PgStaffAccess`` (not reseller
    shop profiles). Quota/limit exhaustion never deletes the web row.
    """
    uname = _norm_pg(pg_username)
    now = time.monotonic()
    cached = _PG_GATE_CACHE.get(uname) if uname else None
    cache_ttl = _PG_GATE_UNAVAILABLE_TTL_SEC if cached and cached[1][1] == PG_UNAVAILABLE_MSG else _PG_GATE_TTL_SEC
    if cached and (now - cached[0]) < cache_ttl:
        return cached[1]

    gate, _admin = await fetch_pg_admin_gate(pg_username)
    cached_at = time.monotonic()
    if gate == "ok":
        result: tuple[bool, str | None] = (True, None)
        if uname:
            _remember(_PG_GATE_LAST_OK, uname, cached_at)
    elif gate == "unreachable":
        last_ok = _PG_GATE_LAST_OK.get(uname) if uname else None
        if last_ok is not None and cached_at - last_ok <= GATE_OUTAGE_GRACE_SEC:
            # Recently confirmed by PasarGuard: keep the session through a short outage,
            # with the same permissions; re-check as soon as the outage cache expires.
            logger.info("PasarGuard unreachable; keeping web access confirmed %.0fs ago", cached_at - last_ok)
            result = (True, None)
            cached_at -= _PG_GATE_TTL_SEC - _PG_GATE_UNAVAILABLE_TTL_SEC
        else:
            # M3: cannot safely resolve PG identity → deny access (do NOT revoke).
            # Never convert an unconfirmed identity into allow / unrestricted menus.
            result = (False, PG_UNAVAILABLE_MSG)
    else:
        _PG_GATE_LAST_OK.pop(uname, None)
        if gate == "missing" and revoke_if_missing:
            try:
                await revoke_web_access(session, pg_username)
            except Exception:
                logger.debug("enforce_pg_admin_web_gate: ignored failure", exc_info=True)
        result = (False, PG_ACCESS_DENIED_MSG)

    if uname:
        _remember(_PG_GATE_CACHE, uname, (cached_at, result))
    return result


async def _detach_pg_staff_fk_deps(session: AsyncSession, staff_id: int) -> None:
    """Clear org_principals / panel_tickets FKs before deleting PgStaffAccess."""
    from sqlalchemy import update

    from app.db.models import PanelTicket
    from app.services.org_principals import purge_principal_for_pg_staff

    sid = int(staff_id)
    if sid <= 0:
        return
    await purge_principal_for_pg_staff(session, sid)
    await session.execute(
        update(PanelTicket)
        .where(PanelTicket.opener_pg_staff_id == sid)
        .values(opener_pg_staff_id=None)
    )


def _norm_pg(username: str | None) -> str:
    return (username or "").strip().lower()


async def list_access_rows(session: AsyncSession) -> list[PgStaffAccess]:
    result = await session.execute(select(PgStaffAccess).order_by(PgStaffAccess.id.desc()))
    return list(result.scalars().all())


async def access_by_pg_username(session: AsyncSession, pg_username: str) -> PgStaffAccess | None:
    uname = _norm_pg(pg_username)
    if not uname:
        return None
    result = await session.execute(
        select(PgStaffAccess).where(PgStaffAccess.pg_username == uname)
    )
    return result.scalar_one_or_none()


async def access_by_web_username(session: AsyncSession, web_username: str) -> PgStaffAccess | None:
    uname = (web_username or "").strip().lower()
    if not uname:
        return None
    result = await session.execute(
        select(PgStaffAccess).where(PgStaffAccess.web_username == uname)
    )
    return result.scalar_one_or_none()


async def reseller_by_pg_username(
    session: AsyncSession, pg_username: str
) -> ResellerProfile | None:
    """Find a reseller profile linked to this PasarGuard admin (case-insensitive)."""
    uname = _norm_pg(pg_username)
    if not uname:
        return None
    result = await session.execute(
        select(ResellerProfile).where(
            ResellerProfile.pg_admin_username.is_not(None),
            func.lower(ResellerProfile.pg_admin_username) == uname,
        )
    )
    return result.scalars().first()


async def conflict_message_for_reseller_link(
    session: AsyncSession,
    pg_username: str,
    *,
    exclude_profile_id: int | None = None,
) -> str | None:
    """Block linking a reseller to a PG admin that another reseller already uses.

    A leftover staff-access row does not block: no session or bot path authorizes with it.
    """
    pg_u = _norm_pg(pg_username)
    if not pg_u:
        return None
    other = await reseller_by_pg_username(session, pg_u)
    if other is not None and (
        exclude_profile_id is None or int(other.id) != int(exclude_profile_id)
    ):
        return (
            f"ادمین پاسارگارد «{pg_u}» قبلاً به نماینده دیگری متصل است"
            f"{f' (یوزر وب: {other.web_username})' if other.web_username else ''}."
        )
    return None


def staff_has_stored_pg_password(row: PgStaffAccess | None) -> bool:
    """True when encrypted PasarGuard password decrypts to a non-empty secret."""
    if row is None:
        return False
    from app.services.secret_box import decrypt_secret

    return bool(decrypt_secret(getattr(row, "pg_admin_password_enc", None)))


def staff_has_stored_pg_api_key(row: PgStaffAccess | None) -> bool:
    """True when encrypted PasarGuard admin API key decrypts to a non-empty secret."""
    if row is None:
        return False
    from app.services.secret_box import decrypt_secret

    return bool(decrypt_secret(getattr(row, "pg_api_key_enc", None)))


def staff_has_pg_auth_secret(row: PgStaffAccess | None) -> bool:
    """True when either API key or password can authenticate this staff to PG."""
    return staff_has_stored_pg_api_key(row) or staff_has_stored_pg_password(row)


def staff_username_aligned(row: PgStaffAccess | None) -> bool:
    """True when web login username equals PG admin username (case-insensitive)."""
    if row is None:
        return False
    web = (getattr(row, "web_username", None) or "").strip().lower()
    pg = _norm_pg(getattr(row, "pg_username", None))
    return bool(web and pg and web == pg)


def staff_remediation_flags(row: PgStaffAccess) -> dict[str, bool]:
    """Flags for Owner UI / status map (Phase D3)."""
    password_ready = staff_has_stored_pg_password(row)
    api_key_ready = staff_has_stored_pg_api_key(row)
    ready = password_ready or api_key_ready
    aligned = staff_username_aligned(row)
    return {
        "credentials_ready": ready,
        "password_ready": password_ready,
        "api_key_ready": api_key_ready,
        "username_aligned": aligned,
        "needs_remediation": (not ready) or (not aligned),
    }


def classify_staff_cohort(row: PgStaffAccess) -> str:
    """Legacy cohort label (L1–L5) for inventory / docs."""
    if not bool(row.is_active):
        return "L5"
    ready = staff_has_pg_auth_secret(row)
    aligned = staff_username_aligned(row)
    if not ready and aligned:
        return "L1"
    if not ready and not aligned:
        return "L2"
    if ready and aligned:
        return "L3"
    return "L4"  # ready + misaligned


async def inventory_staff_remediation(
    session: AsyncSession,
) -> list[dict[str, Any]]:
    """Read-only inventory of pg_staff rows with cohort + readiness flags.

    Never returns passwords or encrypted blobs — ops visibility only.
    """
    rows = await list_access_rows(session)
    out: list[dict[str, Any]] = []
    for row in rows:
        flags = staff_remediation_flags(row)
        out.append(
            {
                "id": int(row.id),
                "pg_username": row.pg_username,
                "web_username": row.web_username,
                "is_active": bool(row.is_active),
                "cohort": classify_staff_cohort(row),
                "pg_role_id": int(row.pg_role_id) if row.pg_role_id else None,
                **flags,
            }
        )
    return out


async def revoke_web_access(
    session: AsyncSession, pg_username: str, *, commit: bool = True
) -> bool:
    row = await access_by_pg_username(session, pg_username)
    if not row:
        return False

    await _detach_pg_staff_fk_deps(session, int(row.id))
    await session.delete(row)
    if commit:
        await session.commit()
    else:
        await session.flush()
    try:
        from app.services.pasarguard import reset_pg

        reset_pg()
    except Exception:
        logger.debug("revoke_web_access: ignored failure", exc_info=True)
    return True


async def resolve_pg_role_id_for_admin(
    pg_username: str, *, client: Any | None = None
) -> int | None:
    """Look up role_id for a PasarGuard admin username.

    ``client`` must be the caller-allowed PG client. Omitting it uses Owner
    ``get_pg()`` — Owner/platform paths only.
    """
    pg = client
    if pg is None:
        from app.services.pasarguard import get_pg

        pg = get_pg()

    try:
        admin = await pg.get_admin(pg_username)
    except Exception:
        return None
    if not isinstance(admin, dict):
        return None
    role = admin.get("role")
    if isinstance(role, dict) and role.get("id") is not None:
        try:
            return int(role["id"])
        except (TypeError, ValueError):
            pass
    for key in ("role_id", "admin_role_id"):
        if admin.get(key) is not None:
            try:
                return int(admin[key])
            except (TypeError, ValueError):
                pass
    return None
