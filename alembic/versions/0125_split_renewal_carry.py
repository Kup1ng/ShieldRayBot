"""Separate renewal carry-over switches for volume and time on customer plans.

Revision ID: 0125_split_renewal_carry
Revises: 0124_auto_renew_offer

Adds ``plans.carry_remaining_volume`` and ``plans.carry_remaining_time`` (NOT NULL, server default
true). Both are filled from the combined ``carry_remaining_quota`` they replace, only when the
columns are added, so every plan keeps its behaviour. The old column stays for one release (kept
true only when both parts carry) and a later release drops it.

Idempotent and PostgreSQL-only. The one UPDATE rewrites the small ``plans`` table and locks it
briefly. The downgrade drops the new columns and keeps every plan row.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0125_split_renewal_carry"
down_revision: Union[str, None] = "0124_auto_renew_offer"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "plans"
SOURCE = "carry_remaining_quota"
# Fixed identifiers, never input.
TARGETS = ("carry_remaining_volume", "carry_remaining_time")


def _columns() -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(TABLE)}


def upgrade() -> None:
    existing = _columns()
    missing = [name for name in TARGETS if name not in existing]
    for name in missing:
        op.add_column(TABLE, sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.true()))
    if missing and SOURCE in existing:
        assignments = ", ".join(f"{name} = {SOURCE}" for name in missing)
        op.execute(sa.text(f"UPDATE {TABLE} SET {assignments} WHERE {SOURCE} IS NOT NULL"))


def downgrade() -> None:
    present = [name for name in TARGETS if name in _columns()]
    for name in present:
        op.drop_column(TABLE, name)
