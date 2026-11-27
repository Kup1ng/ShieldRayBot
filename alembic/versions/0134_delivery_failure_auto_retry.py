"""Automatic retry state for paid orders whose delivery failed.

Revision ID: 0134_delivery_failure_auto_retry
Revises: 0133_cancellation_refund_quote

Adds ``auto_attempts``, ``next_auto_retry_at`` and ``auto_retry_stopped_at`` to
``delivery_failures`` and a partial index for the retry job. Rows that were already open
when the columns are added are marked as stopped: staff were handling them by hand, so the
job never refunds or re-delivers an old order on deploy.

Idempotent and PostgreSQL-only (columns and index are only added when missing). Adding the
columns only touches the catalog; the one UPDATE rewrites the open failure rows, a small set.
The downgrade drops the columns and the index and keeps every failure row.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0134_delivery_failure_auto_retry"
down_revision: Union[str, None] = "0133_cancellation_refund_quote"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "delivery_failures"
INDEX = "ix_delivery_failures_auto_retry"
OPEN_AUTO = "resolved_at IS NULL AND auto_retry_stopped_at IS NULL"
COLUMNS = ("auto_retry_stopped_at", "next_auto_retry_at", "auto_attempts")


def _columns(bind) -> set[str]:
    return {c["name"] for c in sa.inspect(bind).get_columns(TABLE)}


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(TABLE):
        return
    existing = _columns(bind)
    added_stop_column = "auto_retry_stopped_at" not in existing
    if "auto_attempts" not in existing:
        op.add_column(TABLE, sa.Column("auto_attempts", sa.Integer(), nullable=False, server_default="0"))
    if "next_auto_retry_at" not in existing:
        op.add_column(TABLE, sa.Column("next_auto_retry_at", sa.DateTime(timezone=True), nullable=True))
    if added_stop_column:
        op.add_column(TABLE, sa.Column("auto_retry_stopped_at", sa.DateTime(timezone=True), nullable=True))
        op.execute(sa.text(f"UPDATE {TABLE} SET auto_retry_stopped_at = CURRENT_TIMESTAMP WHERE resolved_at IS NULL"))
    if INDEX not in {i["name"] for i in sa.inspect(bind).get_indexes(TABLE)}:
        op.create_index(INDEX, TABLE, ["next_auto_retry_at"], postgresql_where=sa.text(OPEN_AUTO))


def downgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(TABLE):
        return
    if INDEX in {i["name"] for i in sa.inspect(bind).get_indexes(TABLE)}:
        op.drop_index(INDEX, table_name=TABLE)
    existing = _columns(bind)
    for name in COLUMNS:
        if name in existing:
            op.drop_column(TABLE, name)
