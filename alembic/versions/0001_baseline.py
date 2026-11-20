"""Baseline schema matching app.db.models (PGClock 3.8.3 + Phase A).

Revision ID: 0001_baseline
Revises:
Create Date: 2026-08-04

Creates the full application schema via SQLAlchemy metadata and adds the
referral partial unique index required for wallet race protection.

The models no longer define the reseller package tables and columns that 0118 dropped, but
revisions 0002-0117 still expect them, so they are created here in their last shape (0118's
downgrade) and the history replays on an empty database; 0118 removes them again.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.db import Base
import app.db.models  # noqa: F401

revision: str = "0001_baseline"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

REFERRAL_INDEX = (
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_wallet_referral_reason "
    "ON wallet_transactions (user_id, reason) "
    "WHERE reason LIKE 'referral:%'"
)


RETIRED_PACKAGE_REVISION = "0118_drop_reseller_packages"
# Fixed allow-list: the names go into DROP TABLE.
RETIRED_PACKAGE_TABLES = ("reseller_plan_extra_packs", "pg_admin_subscriptions", "volume_holds", "reseller_plans")


def _create_retired_package_schema() -> None:
    path = Path(__file__).with_name(f"{RETIRED_PACKAGE_REVISION}.py")
    spec = importlib.util.spec_from_file_location(RETIRED_PACKAGE_REVISION, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.downgrade()


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    _create_retired_package_schema()
    # Partial unique index is not declared on the ORM model (SQLite/PG both support it).
    op.execute(sa.text(REFERRAL_INDEX))


def downgrade() -> None:
    bind = op.get_bind()
    op.execute(sa.text("DROP INDEX IF EXISTS uq_wallet_referral_reason"))
    for table in RETIRED_PACKAGE_TABLES:
        # CASCADE also drops the foreign keys that model tables still hold to them.
        op.execute(sa.text(f"DROP TABLE IF EXISTS {table} CASCADE"))
    Base.metadata.drop_all(bind=bind)
