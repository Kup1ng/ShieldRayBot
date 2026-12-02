"""Drop fixed reseller packages and per-reseller PasarGuard admins.

Revision ID: 0118_drop_reseller_packages
Revises: 0117_drop_reseller_payg

ShieldRay no longer sells packages to resellers and no longer gives a reseller its own
PasarGuard admin: every shop delivers under the platform's main admin and shop isolation
lives in the database. This revision removes what the packages and the per-reseller admins
stored:

- tables ``reseller_plans``, ``reseller_plan_extra_packs``, ``pg_admin_subscriptions`` and
  ``volume_holds``;
- the ``reseller_profiles`` columns of the panel admin, its credentials and access switches,
  the package link and the capacity and volume-allocation state;
- ``reseller_applications.plan_id`` and ``.order_id`` (applications are approval-only);
- the settings, button labels and colours, screen texts, inbox dismissals and panel alert
  states that only these features used, and the plan categories for reseller packages.

Before anything is dropped:

- unpaid orders of the removed kinds (``res_cap:``, ``res_pkg:``, ``reseller_app:``) are
  cancelled and their pending payments rejected; nothing is refunded or credited here;
- paid orders of those kinds that were never delivered are left ``paid`` (a stuck order the
  owner sees in «تحویل ناموفق», where the money can be returned to the wallet), and their ids
  and amounts are logged;
- applications waiting for a payment are cancelled and applications being provisioned go back
  to ``awaiting_approval``; their ids are logged;
- the dropped PasarGuard admin usernames are logged (never a password or key): the panel keeps
  those admins and their users, so the operator disables the admins by hand.

Idempotent (every step inspects first) and PostgreSQL-only. The downgrade recreates the tables
and columns empty with their old defaults (``reseller_applications.plan_id`` comes back
nullable, as no package can be named for existing rows); the dropped rows, settings, values
and the order and application changes cannot come back.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0118_drop_reseller_packages"
down_revision: Union[str, Sequence[str], None] = "0117_drop_reseller_payg"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

logger = logging.getLogger("alembic.runtime.migration")

PROFILES = "reseller_profiles"
APPLICATIONS = "reseller_applications"
PLANS = "reseller_plans"
# Children of reseller_plans first; the downgrade creates them in reverse order.
DROPPED_TABLES = ("reseller_plan_extra_packs", "pg_admin_subscriptions", "volume_holds", PLANS)
REMOVED_ORDER_NOTE_PATTERNS = ("res_cap:%", "res_pkg:%", "reseller_app:%")
UNPAID_ORDER_STATUSES = ("pending", "awaiting_receipt", "awaiting_approval")
PAID_UNDELIVERED_STATUSES = ("paid", "delivering")
PLATFORM_SETTING_KEYS = (
    "capacity_warn_pct",
    "volume_external_sync_minutes",
    "reseller_pg_panel_base_url",
)
SHARED_SETTING_KEYS = (
    "notify_panel_capacity",
    "btn_adm_plans_aud_resellers",
    "btn_adm_plans_kind_res_fixed",
    "btn_adm_plans_kind_res_addon_vol",
    "btn_adm_plans_kind_res_addon_users",
    "btn_res_addon_packs",
    "btn_res_renew",
    "btn_style_plan_res_fixed",
    "btn_style_plan_res_addon_vol",
    "btn_style_plan_res_addon_users",
    "btn_style_adm_plans_aud_resellers",
    "btn_style_adm_plans_kind_res_fixed",
    "btn_style_adm_plans_kind_res_addon_vol",
    "btn_style_adm_plans_kind_res_addon_users",
    "btn_style_res_renew",
    "btn_style_res_addon_packs",
    "btn_style_res_buy_gb",
    "btn_style_res_buy_users",
    "screen_title_a_plans_resellers",
    "screen_caption_a_plans_resellers",
)
INBOX_ALERT_KEYS = ("capacity_warn",)
PANEL_ALERTS = ("capacity",)
RESELLER_AUDIENCE = "resellers"
APPLICATION_PLAN_INDEX = "ix_reseller_applications_plan_id"


def _profile_columns() -> list[sa.Column]:
    return [
        sa.Column("pg_admin_username", sa.String(128), nullable=True),
        sa.Column("pg_admin_password_enc", sa.Text(), nullable=True),
        sa.Column("pg_api_key_enc", sa.Text(), nullable=True),
        sa.Column("pg_role_id", sa.Integer(), nullable=True),
        sa.Column("share_pg_panel_url", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("allow_pg_panel_access", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("pg_password_rotation_enc", sa.Text(), nullable=True),
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("reseller_plans.id"), nullable=True),
        sa.Column("capacity_warned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("allow_volume_oversell", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("external_allocated_bytes", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("external_alloc_synced_at", sa.DateTime(timezone=True), nullable=True),
    ]


def _application_columns() -> list[sa.Column]:
    return [
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("reseller_plans.id"), nullable=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=True),
    ]


def _create_reseller_plans() -> None:
    def flag(name: str, default: str = "false") -> sa.Column:
        return sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.text(default))

    def number(name: str) -> sa.Column:
        return sa.Column(name, sa.Integer(), nullable=False, server_default=sa.text("0"))

    op.create_table(
        PLANS,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        number("price"),
        flag("can_approve_receipts"),
        sa.Column("web_permissions", sa.Text(), nullable=True),
        sa.Column("bot_permissions", sa.Text(), nullable=True),
        flag("create_pg_admin", "true"),
        flag("create_web_access", "true"),
        flag("share_pg_panel_url"),
        flag("allow_pg_panel_access", "true"),
        sa.Column("pg_role_id", sa.Integer(), nullable=True),
        sa.Column("pg_group_ids", sa.String(255), nullable=True),
        sa.Column("plan_kind", sa.String(32), nullable=False, server_default=sa.text("'subscription'")),
        number("duration_days"),
        number("included_gb"),
        number("included_users"),
        number("addon_gb"),
        number("addon_users"),
        sa.Column("renew_pricing_mode", sa.String(32), nullable=False, server_default=sa.text("'fixed'")),
        flag("allow_buy_extra"),
        number("extra_gb_price"),
        number("extra_user_price"),
        number("renew_price"),
        flag("carry_remaining_period", "true"),
        flag("keep_extras_on_renew", "true"),
        sa.Column("button_style", sa.String(16), nullable=True),
        sa.Column(
            "category_id", sa.Integer(), sa.ForeignKey("plan_categories.id", ondelete="SET NULL"),
            nullable=True, index=True,
        ),
        flag("is_system"),
        flag("is_active", "true"),
        number("sort_order"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def _create_reseller_plan_extra_packs() -> None:
    op.create_table(
        "reseller_plan_extra_packs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "plan_id", sa.Integer(), sa.ForeignKey("reseller_plans.id", ondelete="CASCADE"),
            nullable=False, index=True,
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("button_style", sa.String(16), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("plan_id", "kind", "amount", name="uq_reseller_plan_extra_pack_amount"),
    )
    op.create_index(
        "ix_reseller_plan_extra_packs_plan_kind", "reseller_plan_extra_packs", ["plan_id", "kind"]
    )


def _create_pg_admin_subscriptions() -> None:
    op.create_table(
        "pg_admin_subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("pg_username", sa.String(128), nullable=False, unique=True, index=True),
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("reseller_plans.id"), nullable=True, index=True),
        sa.Column("access_status", sa.String(16), nullable=False, server_default=sa.text("'active'"), index=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True, index=True),
        sa.Column("base_gb", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("base_users", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("extra_gb_purchased", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("extra_users_purchased", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("expired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expiry_disabled_user_ids", sa.Text(), nullable=True),
        sa.Column("last_renewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("renew_generation", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("warn_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def _create_volume_holds() -> None:
    op.create_table(
        "volume_holds",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("shop_id", sa.Integer(), nullable=False),
        sa.Column("hold_key", sa.String(96), nullable=False, unique=True),
        sa.Column("bytes", sa.BigInteger(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_volume_holds_shop_expires", "volume_holds", ["shop_id", "expires_at"])


TABLE_CREATORS: dict[str, Callable[[], None]] = {
    PLANS: _create_reseller_plans,
    "reseller_plan_extra_packs": _create_reseller_plan_extra_packs,
    "pg_admin_subscriptions": _create_pg_admin_subscriptions,
    "volume_holds": _create_volume_holds,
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


def _log_panel_admins(bind: sa.Connection) -> None:
    if "pg_admin_username" not in _columns(bind, PROFILES):
        return
    names = bind.execute(
        sa.text(
            "SELECT pg_admin_username FROM reseller_profiles"
            " WHERE pg_admin_username IS NOT NULL AND pg_admin_username <> '' ORDER BY id"
        )
    ).scalars().all()
    if names:
        logger.warning(
            "reseller packages removal: these PasarGuard admins belonged to shops and are no longer used;"
            " disable them in PasarGuard by hand (their users stay on the panel): %s",
            list(names),
        )


def _order_kind_clause() -> str:
    return " OR ".join(f"note LIKE '{pattern}'" for pattern in REMOVED_ORDER_NOTE_PATTERNS)


def _close_unpaid_orders(bind: sa.Connection) -> None:
    kinds = _order_kind_clause()
    order_ids = bind.execute(
        _keyed(f"SELECT id FROM orders WHERE ({kinds}) AND status IN :unpaid ORDER BY id", unpaid=UNPAID_ORDER_STATUSES),
        {"unpaid": list(UNPAID_ORDER_STATUSES)},
    ).scalars().all()
    if not order_ids:
        return
    bind.execute(
        _keyed("UPDATE orders SET status = 'cancelled' WHERE id IN :ids", ids=()),
        {"ids": list(order_ids)},
    )
    if sa.inspect(bind).has_table("payments"):
        bind.execute(
            _keyed(
                "UPDATE payments SET status = 'rejected',"
                " review_note = 'reseller packages removed: unpaid order cancelled'"
                " WHERE order_id IN :ids AND status = 'pending'",
                ids=(),
            ),
            {"ids": list(order_ids)},
        )
    logger.warning("reseller packages removal: cancelled unpaid package/application orders %s", list(order_ids))


def _report_paid_orders(bind: sa.Connection) -> None:
    kinds = _order_kind_clause()
    rows = bind.execute(
        _keyed(
            f"SELECT id, user_id, amount FROM orders WHERE ({kinds}) AND status IN :paid ORDER BY id",
            paid=PAID_UNDELIVERED_STATUSES,
        ),
        {"paid": list(PAID_UNDELIVERED_STATUSES)},
    ).all()
    if not rows:
        return
    bind.execute(
        _keyed("UPDATE orders SET status = 'paid', service_mutation_pending = false WHERE id IN :ids", ids=()),
        {"ids": [int(row.id) for row in rows]},
    )
    logger.warning(
        "reseller packages removal: paid package/application orders were never delivered and stay 'paid'"
        " in the stuck-order list; refund them to the wallet by hand (id, user_id, amount): %s",
        [(int(row.id), int(row.user_id), int(row.amount)) for row in rows],
    )


def _move_applications(bind: sa.Connection) -> None:
    if not sa.inspect(bind).has_table(APPLICATIONS):
        return
    waiting = bind.execute(
        sa.text("SELECT id FROM reseller_applications WHERE status = 'pending_payment' ORDER BY id")
    ).scalars().all()
    if waiting:
        bind.execute(
            sa.text(
                "UPDATE reseller_applications SET status = 'cancelled',"
                " admin_note = coalesce(admin_note, 'reseller packages removed: payment no longer needed')"
                " WHERE status = 'pending_payment'"
            )
        )
        logger.warning("reseller packages removal: cancelled applications waiting for a payment %s", list(waiting))
    provisioning = bind.execute(
        sa.text("SELECT id FROM reseller_applications WHERE status = 'provisioning' ORDER BY id")
    ).scalars().all()
    if provisioning:
        bind.execute(
            sa.text("UPDATE reseller_applications SET status = 'awaiting_approval' WHERE status = 'provisioning'")
        )
        logger.warning(
            "reseller packages removal: applications being provisioned wait for approval again %s", list(provisioning)
        )


def _delete_rows(bind: sa.Connection) -> None:
    inspector = sa.inspect(bind)
    if inspector.has_table("settings"):
        keys = PLATFORM_SETTING_KEYS + SHARED_SETTING_KEYS
        bind.execute(_keyed("DELETE FROM settings WHERE key IN :keys", keys=()), {"keys": list(keys)})
    if inspector.has_table("reseller_settings"):
        keys = PLATFORM_SETTING_KEYS + SHARED_SETTING_KEYS
        bind.execute(_keyed("DELETE FROM reseller_settings WHERE key IN :keys", keys=()), {"keys": list(keys)})
    if inspector.has_table("panel_inbox_dismissals"):
        bind.execute(
            _keyed("DELETE FROM panel_inbox_dismissals WHERE alert_key IN :keys", keys=()),
            {"keys": list(INBOX_ALERT_KEYS)},
        )
    if inspector.has_table("panel_alert_states"):
        bind.execute(
            _keyed("DELETE FROM panel_alert_states WHERE alert IN :alerts", alerts=()), {"alerts": list(PANEL_ALERTS)}
        )
    if "audience" in _columns(bind, "plan_categories"):
        if PLANS in inspector.get_table_names():
            bind.execute(sa.text("UPDATE reseller_plans SET category_id = NULL"))
        bind.execute(sa.text("DELETE FROM plan_categories WHERE audience = :audience"), {"audience": RESELLER_AUDIENCE})


def _drop_columns(bind: sa.Connection, table: str, columns: list[sa.Column]) -> None:
    present = _columns(bind, table)
    for column in columns:
        if column.name in present:
            op.drop_column(table, column.name)


def _add_columns(bind: sa.Connection, table: str, columns: list[sa.Column]) -> None:
    if not sa.inspect(bind).has_table(table):
        return
    present = _columns(bind, table)
    for column in columns:
        if column.name not in present:
            op.add_column(table, column)


def upgrade() -> None:
    bind = op.get_bind()
    _log_panel_admins(bind)
    if sa.inspect(bind).has_table("orders"):
        _close_unpaid_orders(bind)
        _report_paid_orders(bind)
    _move_applications(bind)
    _delete_rows(bind)
    # The foreign keys to reseller_plans go with their columns, before the table itself.
    _drop_columns(bind, APPLICATIONS, _application_columns())
    _drop_columns(bind, PROFILES, _profile_columns())
    inspector = sa.inspect(bind)
    for table in DROPPED_TABLES:
        if inspector.has_table(table):
            op.drop_table(table)


def downgrade() -> None:
    bind = op.get_bind()
    for table in reversed(DROPPED_TABLES):
        if not sa.inspect(bind).has_table(table):
            TABLE_CREATORS[table]()
    _add_columns(bind, PROFILES, _profile_columns())
    _add_columns(bind, APPLICATIONS, _application_columns())
    if sa.inspect(bind).has_table(APPLICATIONS) and APPLICATION_PLAN_INDEX not in {
        index["name"] for index in sa.inspect(bind).get_indexes(APPLICATIONS)
    }:
        op.create_index(APPLICATION_PLAN_INDEX, APPLICATIONS, ["plan_id"])
