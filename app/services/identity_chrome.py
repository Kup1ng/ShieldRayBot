"""UI-only identity label of the signed-in staff member and the /home presentation router.

Does not grant access, change scope, or map PasarGuard permissions.
"""

from __future__ import annotations

from typing import Any, Mapping

# Which dashboard the signed-in staff member gets (the platform Owner's or a shop's).
HOME_OWNER = "owner"
HOME_SHOP = "shop"


def staff_identity(staff: Mapping[str, Any] | None) -> dict[str, Any]:
    """Presentation dict for the sidebar footer. Never used as an authorization gate."""
    from app.services.platform_identity import is_explicit_owner_staff

    if not staff:
        return {"kind": None, "label": None}
    if is_explicit_owner_staff(staff):
        return {"kind": "owner", "label": "مالک"}
    role = str(staff.get("role") or "").strip()
    if role == "reseller":
        return {"kind": "reseller", "label": "نماینده"}
    if role == "admin":
        return {"kind": "admin_label", "label": "ادمین"}
    return {"kind": None, "label": None}


def resolve_staff_home(staff: Mapping[str, Any] | None) -> tuple[str, str]:
    """Presentation router for /home. Returns (\"home\", HOME_OWNER|HOME_SHOP) or (\"redirect\", path)."""
    from app.services.shop_scope import is_platform_admin, shop_owner_id

    if not staff:
        return ("redirect", "/login")
    if is_platform_admin(staff):
        return ("home", HOME_OWNER)
    if shop_owner_id(staff):
        return ("home", HOME_SHOP)
    return ("redirect", "/security")
