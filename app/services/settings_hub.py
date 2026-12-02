"""The rows of a settings area's list page (DESIGN.md, «Settings areas»): one titled card per group, one row per page."""

from __future__ import annotations

from dataclasses import dataclass

# ``/settings?tab=system`` is the list of the system settings area; the pages keep their own keys.
SYSTEM_LIST_TAB = "system"


@dataclass(frozen=True, slots=True)
class HubRow:
    label: str
    href: str
    description: str
    icon: str


@dataclass(frozen=True, slots=True)
class HubSection:
    key: str
    label: str
    rows: tuple[HubRow, ...]
