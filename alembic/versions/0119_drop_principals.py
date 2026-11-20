"""Drop the principal hierarchy and PasarGuard staff web access.

Revision ID: 0119_drop_principals
Revises: 0118_drop_reseller_packages

ShieldRay no longer has level-1 and level-2 principals with their own PasarGuard admins and web
logins, and no longer lets an existing PasarGuard admin sign in to the web panel. The Owner, the
platform admins and the shops (isolated by shop id in the database) are the only actors. This
revision removes what the two features stored:

- tables ``org_principal_web_identities``, ``org_principal_provisions``, ``org_principals`` and
  ``pg_staff_access``;
- the ``owner_principal_id`` columns (with their foreign keys and indexes) of ``bot_users``,
  ``orders``, ``tickets`` and ``user_services``, and ``panel_tickets.opener_pg_staff_id``;
- the settings, button labels and colours that only these features used, and the inbox
  dismissals saved under a principal's key.

Before anything is dropped:

- open panel tickets opened by a PasarGuard staff login are closed (nobody can answer them
  any more); the tickets and their messages stay as history;
- the counts of what is dropped and the PasarGuard admin usernames of the principals and staff
  logins are logged (never a password, key or hash): the panel keeps those admins and their
  users, so the operator disables the admins by hand.

Idempotent (every step inspects first) and PostgreSQL-only. The table drops are quick (small
tables); the column drops take a brief exclusive lock on each of the four business tables. The
downgrade recreates the tables and columns empty with their old definitions; the dropped rows,
settings and the ticket status change cannot come back.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0119_drop_principals"
down_revision: Union[str, Sequence[str], None] = "0118_drop_reseller_packages"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

logger = logging.getLogger("alembic.runtime.migration")

STAFF = "pg_staff_access"
PRINCIPALS = "org_principals"
PROVISIONS = "org_principal_provisions"
WEB_IDENTITIES = "org_principal_web_identities"
# Children first; the downgrade creates them in reverse order.
DROPPED_TABLES = (WEB_IDENTITIES, PROVISIONS, PRINCIPALS, STAFF)
# Fixed allow-list: the names go into DDL.
OWNER_COLUMN_TABLES = ("bot_users", "orders", "tickets", "user_services")
OWNER_COLUMN = "owner_principal_id"
PANEL_TICKETS = "panel_tickets"
STAFF_TICKET_COLUMN = "opener_pg_staff_id"
STAFF_TICKET_ROLE = "pg_staff"
PLATFORM_SETTING_KEYS = (
    "subordinate_report_enabled",
    "subordinate_report_last",
    "btn_res_add_rep",
    "btn_style_res_add_rep",
)
PRINCIPAL_DISMISSAL_PATTERN = "op:%"


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    ]


def _create_pg_staff_access() -> None:
    op.create_table(
        STAFF,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("pg_username", sa.String(128), nullable=False),
        sa.Column("web_username", sa.String(128), nullable=False),
        sa.Column("web_password_hash", sa.String(255), nullable=False),
        sa.Column("pg_admin_password_enc", sa.Text(), nullable=True),
        sa.Column("pg_api_key_enc", sa.Text(), nullable=True),
        sa.Column("pg_role_id", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("note", sa.Text(), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_pg_staff_access_pg_username", STAFF, ["pg_username"], unique=True)
    op.create_index("ix_pg_staff_access_web_username", STAFF, ["web_username"], unique=True)


def _create_org_principals() -> None:
    op.create_table(
        PRINCIPALS,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("parent_id", sa.Integer(), sa.ForeignKey("org_principals.id"), nullable=True),
        sa.Column("depth", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default=sa.text("'active'")),
        sa.Column("pg_username", sa.String(128), nullable=True),
        sa.Column("pg_password_enc", sa.Text(), nullable=True),
        sa.Column("pg_api_key_enc", sa.Text(), nullable=True),
        sa.Column("reseller_profile_id", sa.Integer(), sa.ForeignKey("reseller_profiles.id"), nullable=True),
        sa.Column("pg_staff_id", sa.Integer(), sa.ForeignKey("pg_staff_access.id"), nullable=True),
        sa.Column("bot_user_id", sa.Integer(), sa.ForeignKey("bot_users.id"), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint("reseller_profile_id", name="uq_org_principals_reseller_profile"),
        sa.UniqueConstraint("pg_staff_id", name="uq_org_principals_pg_staff"),
    )
    for column in ("parent_id", "depth", "status", "pg_username", "bot_user_id"):
        op.create_index(f"ix_org_principals_{column}", PRINCIPALS, [column])
    op.execute(
        sa.text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_org_principals_bot_user_id"
            " ON org_principals (bot_user_id) WHERE bot_user_id IS NOT NULL"
        )
    )
    op.execute(
        sa.text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_org_principals_single_owner"
            " ON org_principals (depth) WHERE depth = 0 AND parent_id IS NULL"
        )
    )


def _create_org_principal_provisions() -> None:
    op.create_table(
        PROVISIONS,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("principal_id", sa.Integer(), sa.ForeignKey("org_principals.id"), nullable=False),
        sa.Column("pg_username", sa.String(128), nullable=False),
        sa.Column("pg_role_id", sa.Integer(), nullable=True),
        sa.Column("created_by_principal_id", sa.Integer(), sa.ForeignKey("org_principals.id"), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default=sa.text("'completed'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("idempotency_key", name="uq_org_principal_provision_idem"),
    )
    for column in ("principal_id", "pg_username", "created_by_principal_id"):
        op.create_index(f"ix_org_principal_provisions_{column}", PROVISIONS, [column])


def _create_org_principal_web_identities() -> None:
    op.create_table(
        WEB_IDENTITIES,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("principal_id", sa.Integer(), sa.ForeignKey("org_principals.id"), nullable=False),
        sa.Column("web_username", sa.String(128), nullable=False),
        sa.Column("web_password_hash", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        *_timestamps(),
        sa.UniqueConstraint("principal_id", name="uq_org_principal_web_identity_principal"),
        sa.UniqueConstraint("web_username", name="uq_org_principal_web_identity_username"),
    )
    op.create_index("ix_org_principal_web_identities_principal_id", WEB_IDENTITIES, ["principal_id"])
    op.create_index("ix_org_principal_web_identities_web_username", WEB_IDENTITIES, ["web_username"])


TABLE_CREATORS: dict[str, Callable[[], None]] = {
    STAFF: _create_pg_staff_access,
    PRINCIPALS: _create_org_principals,
    PROVISIONS: _create_org_principal_provisions,
    WEB_IDENTITIES: _create_org_principal_web_identities,
}


def _columns(bind: sa.Connection, table: str) -> set[str]:
    inspector = sa.inspect(bind)
    if not inspector.has_table(table):
        return set()
    return {column["name"] for column in inspector.get_columns(table)}


def _keyed(statement: str, **lists: Sequence[str]) -> sa.TextClause:
    query = sa.text(statement)
    for name in lists:
        query = query.bindparams(sa.bindparam(name, expanding=True))
    return query


def _count(bind: sa.Connection, table: str) -> int:
    if not sa.inspect(bind).has_table(table):
        return 0
    return int(bind.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar() or 0)


def _admin_names(bind: sa.Connection, table: str) -> list[str]:
    if "pg_username" not in _columns(bind, table):
        return []
    rows = bind.execute(
        sa.text(f"SELECT pg_username FROM {table} WHERE pg_username IS NOT NULL AND pg_username <> '' ORDER BY id")
    ).scalars()
    return [str(name) for name in rows]


def _log_dropped(bind: sa.Connection) -> None:
    counts = {table: _count(bind, table) for table in DROPPED_TABLES}
    if not any(counts.values()):
        return
    logger.warning("principals removal: rows dropped per table %s", counts)
    principals = _admin_names(bind, PRINCIPALS)
    staff = _admin_names(bind, STAFF)
    if principals or staff:
        logger.warning(
            "principals removal: these PasarGuard admins belonged to principals or staff logins and are no"
            " longer used; disable them in PasarGuard by hand (their users stay on the panel):"
            " principals %s, staff logins %s",
            principals,
            staff,
        )


def _close_staff_tickets(bind: sa.Connection) -> None:
    columns = _columns(bind, PANEL_TICKETS)
    if "opener_role" not in columns or "status" not in columns:
        return
    closed = bind.execute(
        sa.text(
            "UPDATE panel_tickets SET status = 'closed', closed_at = coalesce(closed_at, now())"
            " WHERE opener_role = :role AND status <> 'closed' RETURNING id"
        ),
        {"role": STAFF_TICKET_ROLE},
    ).scalars().all()
    if closed:
        logger.warning("principals removal: closed panel tickets opened by staff logins %s", sorted(closed))


def _delete_rows(bind: sa.Connection) -> None:
    inspector = sa.inspect(bind)
    keys = list(PLATFORM_SETTING_KEYS)
    for table in ("settings", "reseller_settings"):
        if inspector.has_table(table):
            bind.execute(_keyed(f"DELETE FROM {table} WHERE key IN :keys", keys=()), {"keys": keys})
    if inspector.has_table("panel_inbox_dismissals"):
        bind.execute(
            sa.text("DELETE FROM panel_inbox_dismissals WHERE staff_key LIKE :pattern"),
            {"pattern": PRINCIPAL_DISMISSAL_PATTERN},
        )


def _drop_column(bind: sa.Connection, table: str, column: str) -> None:
    # Dropping a column also drops its foreign key and index.
    if column in _columns(bind, table):
        op.drop_column(table, column)


def upgrade() -> None:
    bind = op.get_bind()
    _log_dropped(bind)
    _close_staff_tickets(bind)
    _delete_rows(bind)
    for table in OWNER_COLUMN_TABLES:
        _drop_column(bind, table, OWNER_COLUMN)
    _drop_column(bind, PANEL_TICKETS, STAFF_TICKET_COLUMN)
    inspector = sa.inspect(bind)
    for table in DROPPED_TABLES:
        if inspector.has_table(table):
            op.drop_table(table)


def downgrade() -> None:
    bind = op.get_bind()
    # Parents first: pg_staff_access, org_principals, then the tables that point at them.
    for table in reversed(DROPPED_TABLES):
        if not sa.inspect(bind).has_table(table):
            TABLE_CREATORS[table]()
    inspector = sa.inspect(bind)
    for table in OWNER_COLUMN_TABLES:
        if inspector.has_table(table) and OWNER_COLUMN not in _columns(bind, table):
            op.add_column(
                table, sa.Column(OWNER_COLUMN, sa.Integer(), sa.ForeignKey("org_principals.id"), nullable=True)
            )
            op.create_index(f"ix_{table}_{OWNER_COLUMN}", table, [OWNER_COLUMN])
    if inspector.has_table(PANEL_TICKETS) and STAFF_TICKET_COLUMN not in _columns(bind, PANEL_TICKETS):
        op.add_column(
            PANEL_TICKETS,
            sa.Column(STAFF_TICKET_COLUMN, sa.Integer(), sa.ForeignKey("pg_staff_access.id"), nullable=True),
        )
        op.create_index(f"ix_{PANEL_TICKETS}_{STAFF_TICKET_COLUMN}", PANEL_TICKETS, [STAFF_TICKET_COLUMN])
