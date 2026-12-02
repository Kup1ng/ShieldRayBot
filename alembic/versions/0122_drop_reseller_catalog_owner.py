"""Delete the shops' own catalog rows and drop ``owner_reseller_id`` from the catalog tables.

Revision ID: 0122_drop_reseller_catalog_owner
Revises: 0121_drop_mobile_bar_setting

Since 0120 a shop has no catalog of its own: it sells the Owner's plans. 0120 deactivated the
shop-owned plans, add-on packs and plan categories (``owner_reseller_id`` set) and kept the column
for one release. This revision removes them:

1. rows that point at a shop-owned plan through a foreign key without ``ON DELETE``
   (``plan_id`` of ``orders``, ``user_services``, ``points_rules`` and ``funnel_events``) keep their
   row and lose the link: ``plan_id`` becomes NULL. The count per table is logged, and so are the
   ids of the orders that are not in a final status (delivered, rejected or cancelled), for the
   Owner to review;
2. the shop-owned rows of ``service_addon_packs``, ``plans`` and ``plan_categories`` are deleted, in
   that order, and their counts and ids logged. Foreign keys with ``ON DELETE SET NULL`` or
   ``CASCADE`` (pack bindings, automations, shop plan terms, shop charges, catalog discounts and
   plan categories of other rows) are left to the database;
3. the ``owner_reseller_id`` foreign key, index and column are dropped from the three tables.

Idempotent (every step inspects first) and PostgreSQL-only. The UPDATEs scan ``user_services``,
``points_rules`` and ``funnel_events`` once (their ``plan_id`` has no index) and lock only the rows
they change; the column drops take a brief exclusive lock on the three small catalog tables.

Irreversible for the data: the downgrade re-adds the empty nullable column with its foreign key
and index, but the deleted catalog rows and the detached ``plan_id`` links cannot come back.
"""

from __future__ import annotations

import logging
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0122_drop_reseller_catalog_owner"
down_revision: Union[str, Sequence[str], None] = "0121_drop_mobile_bar_setting"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

logger = logging.getLogger("alembic.runtime.migration")

OWNER_COLUMN = "owner_reseller_id"
PLANS = "plans"
ORDERS = "orders"
PLAN_COLUMN = "plan_id"
# Fixed allow-list, in delete order (packs and plans point at categories): the names go into DML and DDL.
CATALOG_TABLES = ("service_addon_packs", PLANS, "plan_categories")
# Fixed allow-list: the tables whose plan_id references plans without ON DELETE; the names go into UPDATEs.
PLAN_REFERENCES = (ORDERS, "user_services", "points_rules", "funnel_events")
FINAL_ORDER_STATUSES = ("delivered", "rejected", "cancelled")


def _columns(bind: sa.Connection, table: str) -> set[str]:
    inspector = sa.inspect(bind)
    if not inspector.has_table(table):
        return set()
    return {column["name"] for column in inspector.get_columns(table)}


def _shop_plan_ids(bind: sa.Connection) -> list[int]:
    if OWNER_COLUMN not in _columns(bind, PLANS):
        return []
    rows = bind.execute(sa.text("SELECT id FROM plans WHERE owner_reseller_id IS NOT NULL ORDER BY id"))
    return [int(plan_id) for plan_id in rows.scalars()]


def _log_open_orders(bind: sa.Connection, plan_ids: list[int]) -> None:
    if not {PLAN_COLUMN, "status"} <= _columns(bind, ORDERS):
        return
    query = sa.text(
        "SELECT id FROM orders WHERE plan_id IN :plan_ids AND status NOT IN :final ORDER BY id"
    ).bindparams(sa.bindparam("plan_ids", expanding=True), sa.bindparam("final", expanding=True))
    open_ids = list(bind.execute(query, {"plan_ids": plan_ids, "final": list(FINAL_ORDER_STATUSES)}).scalars())
    if open_ids:
        logger.warning(
            "shop catalog removal: %s open orders lose their shop-owned plan, review them: %s",
            len(open_ids),
            open_ids,
        )


def _detach_plan_references(bind: sa.Connection, plan_ids: list[int]) -> None:
    """Rows that keep pointing at a shop-owned plan would block its delete; they keep the row without the link."""
    if not plan_ids:
        return
    _log_open_orders(bind, plan_ids)
    detached: dict[str, int] = {}
    for table in PLAN_REFERENCES:
        if PLAN_COLUMN not in _columns(bind, table):
            continue
        query = sa.text(f"UPDATE {table} SET plan_id = NULL WHERE plan_id IN :plan_ids").bindparams(
            sa.bindparam("plan_ids", expanding=True)
        )
        detached[table] = int(bind.execute(query, {"plan_ids": plan_ids}).rowcount or 0)
    logger.warning("shop catalog removal: rows detached from shop-owned plans per table %s", detached)


def _delete_shop_rows(bind: sa.Connection) -> None:
    for table in CATALOG_TABLES:
        if OWNER_COLUMN not in _columns(bind, table):
            continue
        deleted = sorted(
            bind.execute(sa.text(f"DELETE FROM {table} WHERE owner_reseller_id IS NOT NULL RETURNING id")).scalars()
        )
        if deleted:
            logger.warning("shop catalog removal: deleted %s shop-owned rows of %s: %s", len(deleted), table, deleted)


def _drop_owner_column(bind: sa.Connection, table: str) -> None:
    if OWNER_COLUMN not in _columns(bind, table):
        return
    inspector = sa.inspect(bind)
    for foreign_key in inspector.get_foreign_keys(table):
        if foreign_key["constrained_columns"] == [OWNER_COLUMN] and foreign_key.get("name"):
            op.drop_constraint(foreign_key["name"], table, type_="foreignkey")
    for index in inspector.get_indexes(table):
        if index["column_names"] == [OWNER_COLUMN] and index.get("name"):
            op.drop_index(index["name"], table_name=table)
    op.drop_column(table, OWNER_COLUMN)


def upgrade() -> None:
    bind = op.get_bind()
    _detach_plan_references(bind, _shop_plan_ids(bind))
    _delete_shop_rows(bind)
    for table in CATALOG_TABLES:
        _drop_owner_column(bind, table)


def downgrade() -> None:
    """Re-add the empty column with its foreign key and index; the deleted rows and links stay gone."""
    bind = op.get_bind()
    for table in reversed(CATALOG_TABLES):
        if not sa.inspect(bind).has_table(table):
            continue
        if OWNER_COLUMN not in _columns(bind, table):
            op.add_column(table, sa.Column(OWNER_COLUMN, sa.Integer(), sa.ForeignKey("bot_users.id"), nullable=True))
        index = f"ix_{table}_{OWNER_COLUMN}"
        if index not in {row["name"] for row in sa.inspect(bind).get_indexes(table)}:
            op.create_index(index, table, [OWNER_COLUMN])
