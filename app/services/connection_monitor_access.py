"""Explicit main-bot Owner authorization for private monitoring configuration."""

from __future__ import annotations

from dataclasses import dataclass

from app.services.authz import AuthzContext, PrincipalKind, can_shop


MONITOR_VIEW_PERMISSION = "connection_status"
MONITOR_MANAGE_PERMISSION = "connection_status_manage"
MONITOR_ACCESS_DENIED = "دسترسی به مدیریت وضعیت اتصال مجاز نیست."


@dataclass(frozen=True, slots=True)
class MonitorAccess:
    authz: AuthzContext
    is_main_bot: bool


def require_monitor_owner(access: MonitorAccess) -> None:
    """Only the Owner on the main bot may read or change the monitoring configuration."""
    ctx = access.authz
    if access.is_main_bot is not True or ctx.kind is not PrincipalKind.OWNER:
        raise ValueError(MONITOR_ACCESS_DENIED)
    if not can_shop(ctx, MONITOR_VIEW_PERMISSION) or not can_shop(ctx, MONITOR_MANAGE_PERMISSION):
        raise ValueError(MONITOR_ACCESS_DENIED)
