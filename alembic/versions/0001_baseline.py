"""Baseline schema matching app.db.models (PGClock 3.8.3 + Phase A).

Revision ID: 0001_baseline
Revises:
Create Date: 2026-08-04

Creates the full application schema via SQLAlchemy metadata and adds the
referral partial unique index required for wallet race protection.

The models no longer define the reseller package tables and columns that 0118 dropped, the
principal and PasarGuard staff tables and columns that 0119 dropped, nor the shop-owner column of
the catalog tables that 0122 dropped, but earlier revisions still expect them, so they are created
here in their last shape (the downgrades of 0118, 0119 and 0122) and the history replays on an
empty database; 0118, 0119 and 0122 remove them again.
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


# Revisions that dropped what the models no longer define; their downgrades rebuild it here.
RETIRED_SCHEMA_REVISIONS = (
    "0118_drop_reseller_packages",
    "0119_drop_principals",
    "0122_drop_reseller_catalog_owner",
)
# Fixed allow-list: the names go into DROP TABLE.
RETIRED_TABLES = (
    "reseller_plan_extra_packs",
    "pg_admin_subscriptions",
    "volume_holds",
    "reseller_plans",
    "org_principal_web_identities",
    "org_principal_provisions",
    "org_principals",
    "pg_staff_access",
)


def _create_retired_schema(revision_name: str) -> None:
    path = Path(__file__).with_name(f"{revision_name}.py")
    spec = importlib.util.spec_from_file_location(revision_name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.downgrade()


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    for revision_name in RETIRED_SCHEMA_REVISIONS:
        _create_retired_schema(revision_name)
    # Partial unique index is not declared on the ORM model (SQLite/PG both support it).
    op.execute(sa.text(REFERRAL_INDEX))


def downgrade() -> None:
    bind = op.get_bind()
    op.execute(sa.text("DROP INDEX IF EXISTS uq_wallet_referral_reason"))
    for table in RETIRED_TABLES:
        # CASCADE also drops the foreign keys that model tables still hold to them.
        op.execute(sa.text(f"DROP TABLE IF EXISTS {table} CASCADE"))
    Base.metadata.drop_all(bind=bind)
