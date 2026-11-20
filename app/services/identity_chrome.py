"""UI-only identity label of the signed-in staff member and the /home presentation router.

Does not grant access, change scope, or map PasarGuard permissions.
"""

from __future__ import annotations

from typing import Any, Mapping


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
    """Presentation router for /home. Returns (\"template\"|\"redirect\", value)."""
    from app.services.shop_scope import is_platform_admin, shop_owner_id

    if not staff:
        return ("redirect", "/login")
    if is_platform_admin(staff):
        return ("template", "home.html")
    if shop_owner_id(staff):
        return ("template", "reseller_home.html")
    return ("redirect", "/security")
