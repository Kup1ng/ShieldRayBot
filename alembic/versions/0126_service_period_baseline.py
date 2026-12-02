"""Usage at the start of a service's current period.

Revision ID: 0126_service_period_baseline
Revises: 0125_split_renewal_carry

Adds nullable ``period_used_baseline_bytes`` and ``period_lifetime_baseline_bytes`` to
``user_services``. A renewal stores the panel usage at the moment it opened the period, so
the bot shows and alerts on this period's volume instead of the lifetime total. Existing rows
stay NULL and keep showing the raw panel numbers until their next renewal.

Idempotent and PostgreSQL-only (columns are only added when missing). Adding nullable columns
without a default only touches the catalog, so the lock on ``user_services`` is brief. The
downgrade drops the two columns and keeps every service row.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0126_service_period_baseline"
down_revision: Union[str, None] = "0125_split_renewal_carry"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "user_services"
COLUMNS = ("period_used_baseline_bytes", "period_lifetime_baseline_bytes")


def _columns(bind) -> set[str]:
    return {c["name"] for c in sa.inspect(bind).get_columns(TABLE)}


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(TABLE):
        return
    for name in [name for name in COLUMNS if name not in _columns(bind)]:
        op.add_column(TABLE, sa.Column(name, sa.BigInteger(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(TABLE):
        return
    for name in [name for name in COLUMNS if name in _columns(bind)]:
        op.drop_column(TABLE, name)
