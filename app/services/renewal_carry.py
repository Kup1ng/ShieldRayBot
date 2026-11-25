"""Whether renewing onto a plan keeps the service's leftover volume and time.

A small module of its own so settings, timing and renewal code can all read the rule without
importing the order services.
"""

from __future__ import annotations

from typing import Any


def plan_carries_remaining_quota(plan: Any) -> bool:
    """Whether renewing onto ``plan`` keeps leftover volume and time (default yes)."""
    return bool(getattr(plan, "carry_remaining_quota", True))
