"""JSON of an account hold for the React panel: a list row's state and an edit screen's section.

``ops`` names what this staff member may do now (``disable`` or ``enable``); the POST endpoint
checks every permission again, so the list is only what the screen offers.
"""

from __future__ import annotations

from typing import Any

from app.services.account_hold_actions import HoldPanel, HoldRow
from app.services.account_holds import STATUS_APPLYING, STATUS_HELD

OP_DISABLE = "disable"
OP_ENABLE = "enable"
# Release can start only while the hold is still turning things off or holds them.
RELEASE_FROM = (STATUS_APPLYING, STATUS_HELD)
TURNED_OFF_STATES = ("disabled", "left")
WAITING_STATES = ("pending", "sending", "enabling")


def hold_ops(*, has_hold: bool, status: str | None, releasable: bool) -> list[str]:
    if not has_hold:
        return [OP_DISABLE]
    return [OP_ENABLE] if releasable and status in RELEASE_FROM else []


def row_hold_fields(row: HoldRow | None, *, may_hold: bool) -> dict[str, Any]:
    """``account_hold`` (open hold or None) and ``account_hold_ops`` of one list row."""
    if not may_hold:
        return {"account_hold": None, "account_hold_ops": []}
    if row is None:
        return {"account_hold": None, "account_hold_ops": hold_ops(has_hold=False, status=None, releasable=False)}
    return {
        "account_hold": {"status": row.status, "releasable": row.releasable},
        "account_hold_ops": hold_ops(has_hold=True, status=row.status, releasable=row.releasable),
    }


def panel_hold_payload(panel: HoldPanel | None) -> dict[str, Any] | None:
    """The account hold section of a customer or reseller screen; None when the staff may not use it."""
    if panel is None:
        return None
    hold = panel.hold
    section: dict[str, Any] = {
        "scope": "platform" if panel.platform else "shop",
        "ops": hold_ops(has_hold=hold is not None, status=hold.status if hold else None,
                        releasable=bool(hold and hold.releasable)),
        "hold": None,
    }
    if hold is not None:
        progress = hold.progress
        section["hold"] = {
            "status": hold.status,
            "reason": hold.reason or "",
            "actor": hold.actor or "",
            "turned_off": sum(progress.get(state, 0) for state in TURNED_OFF_STATES),
            "already_off": progress.get("skipped", 0),
            "waiting": sum(progress.get(state, 0) for state in WAITING_STATES),
            "releasable": hold.releasable,
        }
    return section
