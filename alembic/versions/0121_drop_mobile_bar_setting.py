"""Delete the saved order of the web panel's phone bottom bar.

Revision ID: 0121_drop_mobile_bar_setting
Revises: 0120_reseller_discounts

The React panel has no phone bottom bar, so the Owner's page order for it (the ``settings`` row
``panel_mobile_bar``) has nothing left to read it. This revision deletes that row. Idempotent
(a missing table or row is a no-op) and PostgreSQL-only; it touches one row. The downgrade
cannot bring the order back and leaves the table as it is: with no row, the old bar used its
default order.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0121_drop_mobile_bar_setting"
down_revision: Union[str, Sequence[str], None] = "0120_reseller_discounts"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SETTINGS = "settings"
MOBILE_BAR_KEY = "panel_mobile_bar"


def upgrade() -> None:
    bind = op.get_bind()
    if sa.inspect(bind).has_table(SETTINGS):
        bind.execute(sa.text("DELETE FROM settings WHERE key = :key"), {"key": MOBILE_BAR_KEY})


def downgrade() -> None:
    """Nothing to restore: the deleted order is gone, and the old bar treated a missing row as its default."""
