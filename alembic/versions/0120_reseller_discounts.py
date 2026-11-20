"""Reseller discount model: shops sell the Owner's plans and pay a discounted price.

Revision ID: 0120_reseller_discounts
Revises: 0119_drop_principals

A shop no longer has its own catalog. It sells the Owner's plans in its scope at its own
price and pays the Owner, from its platform wallet, the Owner's price less a discount percent
(fixed, or from Owner-defined monthly levels). This revision adds:

- ``reseller_profiles.discount_mode`` (``level`` | ``fixed``), ``.discount_percent`` (0-100) and
  ``.plan_scope`` (``all`` | ``selected``), with CHECK constraints;
- ``reseller_plan_terms``: per shop and Owner plan, whether the Owner selected it and the shop's
  own sale price;
- ``reseller_discount_levels``: the Owner's levels (unique monthly minimum, percent 0-100);
- ``reseller_order_charges``: one charge per shop order (unique ``order_id``), with a partial
  index for a shop's settled charges in one Jalali month.

Shop-owned catalog rows (plans, add-on packs and plan categories with ``owner_reseller_id``)
are deactivated and their counts and ids logged; the ``owner_reseller_id`` columns stay this
release. A shop that held the old ``plans`` permission (its own catalog) gets ``my_prices`` (its
prices on the Owner's plans) in its place, so its owner keeps a catalog screen after the upgrade;
the downgrade swaps it back. Idempotent (every step inspects first) and PostgreSQL-only; the UPDATEs touch only the
shop rows of the catalog tables, which are small. The downgrade drops the new tables, columns
and constraints; it does not reactivate the shop catalog rows this upgrade deactivated.
"""

from __future__ import annotations

import logging
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0120_reseller_discounts"
down_revision: Union[str, Sequence[str], None] = "0119_drop_principals"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

logger = logging.getLogger("alembic.runtime.migration")

PROFILES = "reseller_profiles"
TERMS = "reseller_plan_terms"
LEVELS = "reseller_discount_levels"
CHARGES = "reseller_order_charges"
# Children first; the upgrade creates them in reverse order.
NEW_TABLES = (CHARGES, TERMS, LEVELS)
# Fixed allow-list: these names go into UPDATE statements.
SHOP_CATALOG_TABLES = ("plans", "service_addon_packs", "plan_categories")
PROFILE_CHECKS = {
    "ck_reseller_profiles_discount_mode": "discount_mode IN ('level', 'fixed')",
    "ck_reseller_profiles_discount_percent": "discount_percent >= 0 AND discount_percent <= 100",
    "ck_reseller_profiles_plan_scope": "plan_scope IN ('all', 'selected')",
}
SETTLED_MONTH_INDEX = "ix_reseller_order_charges_settled_month"
OPEN_INDEX = "ix_reseller_order_charges_open"
# Fixed allow-list: these names go into SELECT and UPDATE statements.
PERMISSION_COLUMNS = ("web_permissions", "bot_permissions")
OLD_CATALOG_PERMISSION = "plans"
PRICES_PERMISSION = "my_prices"
RESELLER_CREATED_INDEX = "ix_reseller_order_charges_reseller_created"


def _profile_columns() -> list[sa.Column]:
    return [
        sa.Column("discount_mode", sa.String(8), nullable=False, server_default=sa.text("'level'")),
        sa.Column("discount_percent", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("plan_scope", sa.String(8), nullable=False, server_default=sa.text("'all'")),
    ]


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    ]


def _create_levels() -> None:
    op.create_table(
        LEVELS,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("title", sa.String(64), nullable=False),
        sa.Column("min_monthly_amount", sa.BigInteger(), nullable=False),
        sa.Column("discount_percent", sa.Integer(), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("min_monthly_amount", name="uq_reseller_discount_levels_min_amount"),
        sa.CheckConstraint("min_monthly_amount >= 0", name="ck_reseller_discount_levels_min_amount"),
        sa.CheckConstraint(
            "discount_percent >= 0 AND discount_percent <= 100", name="ck_reseller_discount_levels_percent"
        ),
    )


def _create_terms() -> None:
    op.create_table(
        TERMS,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("reseller_id", sa.Integer(), sa.ForeignKey("bot_users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_selected", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("sale_price", sa.Integer(), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint("reseller_id", "plan_id", name="uq_reseller_plan_terms_reseller_plan"),
        sa.CheckConstraint("sale_price IS NULL OR sale_price > 0", name="ck_reseller_plan_terms_sale_price"),
    )
    op.create_index("ix_reseller_plan_terms_reseller_id", TERMS, ["reseller_id"])
    op.create_index("ix_reseller_plan_terms_plan_id", TERMS, ["plan_id"])


def _create_charges() -> None:
    op.create_table(
        CHARGES,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reseller_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("plans.id", ondelete="SET NULL"), nullable=True),
        sa.Column(
            "addon_pack_id", sa.Integer(), sa.ForeignKey("service_addon_packs.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("list_amount", sa.BigInteger(), nullable=False),
        sa.Column("percent", sa.Integer(), nullable=False),
        sa.Column("charged_amount", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default=sa.text("'reserved'")),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("wallet_idempotency_key", sa.String(96), nullable=False),
        sa.Column("refund_idempotency_key", sa.String(96), nullable=True),
        sa.Column("month_key", sa.String(7), nullable=False),
        *_timestamps(),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("order_id", name="uq_reseller_order_charges_order"),
        sa.CheckConstraint(
            "status IN ('reserved', 'settled', 'refunded', 'review')", name="ck_reseller_order_charges_status"
        ),
        sa.CheckConstraint("percent >= 0 AND percent <= 100", name="ck_reseller_order_charges_percent"),
        sa.CheckConstraint("list_amount >= 0 AND charged_amount >= 0", name="ck_reseller_order_charges_amounts"),
    )


def _create_charge_indexes(bind: sa.Connection) -> None:
    existing = {index["name"] for index in sa.inspect(bind).get_indexes(CHARGES)}
    if SETTLED_MONTH_INDEX not in existing:
        op.create_index(
            SETTLED_MONTH_INDEX, CHARGES, ["reseller_id", "month_key"], postgresql_where=sa.text("status = 'settled'")
        )
    if OPEN_INDEX not in existing:
        op.create_index(
            OPEN_INDEX, CHARGES, ["updated_at"], postgresql_where=sa.text("status IN ('reserved', 'review')")
        )
    if RESELLER_CREATED_INDEX not in existing:
        op.create_index(RESELLER_CREATED_INDEX, CHARGES, ["reseller_id", "id"])


def _add_profile_columns(bind: sa.Connection) -> None:
    inspector = sa.inspect(bind)
    if not inspector.has_table(PROFILES):
        return
    present = {column["name"] for column in inspector.get_columns(PROFILES)}
    for column in _profile_columns():
        if column.name not in present:
            op.add_column(PROFILES, column)
    checks = {check["name"] for check in sa.inspect(bind).get_check_constraints(PROFILES)}
    for name, condition in PROFILE_CHECKS.items():
        if name not in checks:
            op.create_check_constraint(name, PROFILES, condition)


def _create_tables(bind: sa.Connection) -> None:
    tables = set(sa.inspect(bind).get_table_names())
    creators = {LEVELS: _create_levels, TERMS: _create_terms, CHARGES: _create_charges}
    for table in reversed(NEW_TABLES):
        if table not in tables:
            creators[table]()
    _create_charge_indexes(bind)


def _deactivate_shop_catalog(bind: sa.Connection) -> None:
    """Shops sell the Owner's catalog now; their own rows stop being sold (kept for history)."""
    tables = set(sa.inspect(bind).get_table_names())
    for table in SHOP_CATALOG_TABLES:
        if table not in tables:
            continue
        ids = list(
            bind.execute(
                sa.text(
                    f"UPDATE {table} SET is_active = false "
                    "WHERE owner_reseller_id IS NOT NULL AND is_active = true RETURNING id"
                )
            ).scalars()
        )
        if ids:
            logger.warning("deactivated %s shop-owned rows of %s: %s", len(ids), table, sorted(ids))


def _swap_permission(csv: str | None, old: str, new: str) -> str | None:
    """The comma-separated keys with ``old`` replaced by ``new`` (once, order kept)."""
    keys = [key.strip() for key in (csv or "").split(",") if key.strip()]
    if old not in keys:
        return csv
    swapped: list[str] = []
    for key in keys:
        key = new if key == old else key
        if key not in swapped:
            swapped.append(key)
    return ",".join(swapped)


def _carry_permission(bind: sa.Connection, old: str, new: str) -> None:
    """Move one feature key of every shop to another; shops are few, so their rows are read at once."""
    present = {column["name"] for column in sa.inspect(bind).get_columns(PROFILES)}
    columns = [column for column in PERMISSION_COLUMNS if column in present]
    if not columns:
        return
    rows = bind.execute(sa.text(f"SELECT id, user_id, {', '.join(columns)} FROM {PROFILES}")).mappings().all()
    moved: list[int] = []
    for row in rows:
        swapped = {column: _swap_permission(row[column], old, new) for column in columns}
        changed = {column: value for column, value in swapped.items() if value != row[column]}
        if not changed:
            continue
        assignments = ", ".join(f"{column} = :{column}" for column in changed)
        bind.execute(sa.text(f"UPDATE {PROFILES} SET {assignments} WHERE id = :id"), {"id": row["id"], **changed})
        moved.append(int(row["user_id"]))
    if moved:
        logger.warning("shop permission %s replaced by %s for %s shops: %s", old, new, len(moved), sorted(moved))


def upgrade() -> None:
    bind = op.get_bind()
    _add_profile_columns(bind)
    _create_tables(bind)
    _deactivate_shop_catalog(bind)
    _carry_permission(bind, OLD_CATALOG_PERMISSION, PRICES_PERMISSION)


def downgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    for table in NEW_TABLES:
        if table in tables:
            op.drop_table(table)
    if PROFILES not in tables:
        return
    _carry_permission(bind, PRICES_PERMISSION, OLD_CATALOG_PERMISSION)
    checks = {check["name"] for check in sa.inspect(bind).get_check_constraints(PROFILES)}
    for name in PROFILE_CHECKS:
        if name in checks:
            op.drop_constraint(name, PROFILES, type_="check")
    present = {column["name"] for column in sa.inspect(bind).get_columns(PROFILES)}
    for column in _profile_columns():
        if column.name in present:
            op.drop_column(PROFILES, column.name)
    logger.warning("0120 downgrade: shop-owned plans, packs and categories stay deactivated")
