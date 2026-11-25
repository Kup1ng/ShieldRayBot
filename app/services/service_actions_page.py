"""How the numbers of the «کارهای مشتری روی سرویس» settings section are kept in range.

The section is the customer's own actions on a service. Saving clamps every number to the same
bounds the services read with, so a value typed past a limit is stored as the limit.
"""

from __future__ import annotations

from collections.abc import Mapping, MutableMapping

from app.services.service_freeze_settings import FREEZE_BOUNDS
from app.services.service_transfer_settings import TRANSFER_BOUNDS

NUMBER_BOUNDS: dict[str, tuple[int, int]] = {**FREEZE_BOUNDS, **TRANSFER_BOUNDS}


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
