"""Principal web-login rows as older installs still hold them, for tests of hierarchy and bot binding.

The panel no longer creates these rows (principal web logins were removed with the PasarGuard
pages); the table stays, so tests seed it directly.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import OrgPrincipalWebIdentity
from app.services.web_auth import hash_password


async def legacy_web_identity(
    session: AsyncSession,
    *,
    principal_id: int,
    web_username: str,
    password: str,
    is_active: bool = True,
) -> OrgPrincipalWebIdentity:
    row = OrgPrincipalWebIdentity(
        principal_id=int(principal_id),
        web_username=web_username.strip().lower(),
        web_password_hash=hash_password(password),
        is_active=is_active,
    )
    session.add(row)
    await session.flush()
    return row


async def web_identity_by_username(session: AsyncSession, web_username: str) -> OrgPrincipalWebIdentity | None:
    result = await session.execute(
        select(OrgPrincipalWebIdentity).where(OrgPrincipalWebIdentity.web_username == web_username.strip().lower())
    )
    return result.scalar_one_or_none()
