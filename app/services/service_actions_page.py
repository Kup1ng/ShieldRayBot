"""How the «کارهای مشتری روی سرویس» and «لغو سرویس» settings values are kept valid before saving.

The sections are the customer's own actions on a service. Saving clamps every number to the same
bounds the services read with, so a value typed past a limit is stored as the limit, and replaces a
choice that is not offered with its default.
"""

from __future__ import annotations

from collections.abc import Mapping, MutableMapping

from app.services.service_cancellation_settings import CANCEL_BOUNDS, normalize_choices
from app.services.service_freeze_settings import FREEZE_BOUNDS
from app.services.service_transfer_settings import TRANSFER_BOUNDS
from app.services.service_link_reset_settings import LINK_RESET_BOUNDS

NUMBER_BOUNDS: dict[str, tuple[int, int]] = {**FREEZE_BOUNDS, **TRANSFER_BOUNDS, **LINK_RESET_BOUNDS, **CANCEL_BOUNDS}
# Settings tabs rendered with service_actions_context.
SERVICE_ACTION_TABS = frozenset({"service_actions", "service_cancel"})


def clamp_service_action_numbers(payload: MutableMapping[str, str], bounds: Mapping[str, tuple[int, int]] = NUMBER_BOUNDS) -> None:
    """Keep each submitted number inside its bounds; a value that is not a whole number is not saved."""
    for key, (low, high) in bounds.items():
        if key not in payload:
            continue
        raw = str(payload[key]).strip()
        if not raw.lstrip("-").isdigit():
            payload.pop(key)
            continue
        payload[key] = str(min(max(int(raw), low), high))


def normalize_service_action_values(payload: MutableMapping[str, str]) -> None:
    """Clamp the sections' numbers and keep their choices to the offered ones, before saving."""
    clamp_service_action_numbers(payload)
    normalize_choices(payload)
