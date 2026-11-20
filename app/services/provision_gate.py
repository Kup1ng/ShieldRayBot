"""Shared Provision Gate: PasarGuard role quota for staff that act with their own panel identity.

Every create or renewal that a PasarGuard staff member or principal makes through their own
panel admin passes through here, so their role limits (volume, duration, user count) are
enforced the same way on the web and in the bot. Shop deliveries run under the platform's main
admin and are bounded by the shop's own catalog, so they are not gated here.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.pg_quota import (
    PgQuotaError,
    assert_can_create_user,
    assert_can_modify_user,
    assert_can_mutate_owned_users,
)


class ProvisionError(Exception):
    """Unified provision failure (role quota)."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


def _wrap(exc: PgQuotaError) -> ProvisionError:
    return ProvisionError(getattr(exc, "message", str(exc)))


async def assert_provision_create(
    session: AsyncSession,
    *,
    staff: dict | None = None,
    data_limit: int | None = None,
    expire_ts: int | None = None,
    hwid_limit: int | None = None,
    from_template: bool = False,
    quantity: int = 1,
) -> None:
    """Gate for a staff member creating users with their own panel identity."""
    if staff is None:
        return
    try:
        await assert_can_create_user(
            staff,
            data_limit=data_limit,
            expire_ts=expire_ts,
            hwid_limit=hwid_limit,
            from_template=from_template,
            quantity=quantity,
            session=session,
        )
    except PgQuotaError as e:
        raise _wrap(e) from e


async def assert_provision_renew(
    session: AsyncSession,
    *,
    staff: dict | None = None,
    data_limit: int | None = None,
    expire_ts: int | None = None,
    from_template: bool = False,
    to_on_hold: bool = False,
) -> None:
    """Gate for renewals / template re-apply (``to_on_hold``: the renewal moves the user to on-hold)."""
    if staff is None:
        return
    try:
        if from_template:
            await assert_can_mutate_owned_users(staff, session=session)
        else:
            await assert_can_modify_user(
                staff,
                data_limit=data_limit,
                expire_ts=expire_ts,
                data_limit_changed=data_limit is not None,
                expire_changed=expire_ts is not None,
                to_on_hold=to_on_hold,
                session=session,
            )
    except PgQuotaError as e:
        raise _wrap(e) from e


async def assert_provision_mutate(session: AsyncSession, staff: dict) -> None:
    """Gate for generic owned-user mutations that still commit resources (reset, etc.)."""
    try:
        await assert_can_mutate_owned_users(staff, session=session)
    except PgQuotaError as e:
        raise _wrap(e) from e
