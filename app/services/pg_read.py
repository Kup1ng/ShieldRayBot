"""Phase C1/C5 — tenant-safe PasarGuard read client selection.

Rules:
- Platform admin/Owner → owner client (`get_pg()`)
- Shop staff → denied: a shop has no panel admin of its own, so it never lists panel
  resources; its services are read through their local rows
- Any other session → fail closed
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.pasarguard import PasarGuardClient, get_pg
from app.services.shop_scope import is_platform_admin

# Shown when a restricted session cannot safely read PG resources.
PG_READ_ISOLATION_MSG = (
    "خواندن امن داده‌های پاسارگارد برای این حساب ممکن نیست "
    "— اعتبارنامه پاسارگارد ذخیره نشده است"
)


class PgReadDenied(Exception):
    """No tenant-safe PG read client for this session."""

    def __init__(self, message: str = PG_READ_ISOLATION_MSG):
        self.message = message
        super().__init__(message)


def staff_pg_credentials_ready(staff: dict | None) -> bool:
    """True when the session may read PG resources: only the platform admin may."""
    return bool(staff) and is_platform_admin(staff)


async def staff_pg_read_client(
    session: AsyncSession | None,
    staff: dict | None,
) -> PasarGuardClient:
    """Return the PG client allowed for LIST/GET of panel resources.

    Only the platform admin reads through the main admin's client; a shop or
    any other session gets ``PgReadDenied`` (a shop reads its services through
    their local rows).
    """
    if not staff:
        raise PgReadDenied("نشست نامعتبر است")
    if is_platform_admin(staff):
        return get_pg()
    raise PgReadDenied(PG_READ_ISOLATION_MSG)


def trust_pg_list_scope(staff: dict | None) -> bool:
    """When True, allow-list None means keep client-scoped results.

    When False (no own client), allow-list None must fail closed.
    """
    if not staff or is_platform_admin(staff):
        return True
    return staff_pg_credentials_ready(staff)


def empty_pg_read_payload() -> dict[str, Any]:
    return {
        "users": [],
        "templates": [],
        "groups": [],
        "hosts": [],
        "nodes": [],
        "inbounds": [],
        "inbound_tags": [],
        "details": None,
        "read_denied": True,
        "read_denied_msg": PG_READ_ISOLATION_MSG,
    }


async def fetch_own_admin_meta(username: str) -> dict | None:
    """Read-only owner-token lookup of ONE admin by exact username.

    Security invariant:
    - Callers MUST pass the authenticated admin's own PG username.
    - Never use this as a general PG client or to list other admins.
    - Returns None unless the payload username matches (case-insensitive).

    Used when a limited role cannot ``GET /api/admins`` (list) but still needs
    their own quota / role metadata for the web overview — same data they see
    in native PasarGuard about themselves.
    """
    uname = (username or "").strip()
    if not uname:
        return None
    try:
        admin = await get_pg().get_admin(uname)
    except Exception:
        return None
    if not isinstance(admin, dict):
        return None
    got = str(admin.get("username") or "").strip()
    if not got or got.lower() != uname.lower():
        return None
    return admin
