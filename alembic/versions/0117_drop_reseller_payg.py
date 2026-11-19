"""Drop reseller pay-as-you-go billing: its tables, columns and settings.

Revision ID: 0117_drop_reseller_payg
Revises: 0116_merge_entry_approvals

ShieldRay no longer bills resellers per use. This revision removes everything the PAYG
billing, the credit line and level-2 child pricing stored:

- tables ``reseller_charges``, ``payg_panel_snapshots``, ``shop_credit_accounts``,
  ``credit_statements``, ``credit_events``, ``child_price_plans``,
  ``reseller_billing_rates`` and ``reseller_billing_transactions``;
- the PAYG columns of ``reseller_profiles`` and ``reseller_plans`` (``billing_mode``, the
  billing balance, watermark, suspension, alert and per-use price columns);
- the platform settings ``billing_*`` and ``credit_*``, the PAYG button labels and colours
  (platform and shop), and the inbox dismissals of the removed PAYG alerts.

Before ``reseller_plans.billing_mode`` is dropped, every PAYG package is switched off: it
has no fixed capacity, so selling it as a fixed package would create an unlimited admin.
Shops still suspended for an empty PAYG wallet are logged, because the list of panel users
the suspension disabled is dropped with them and those users must be re-enabled by hand.

Idempotent (every step inspects first) and PostgreSQL-only. The downgrade recreates the
tables and columns empty with their old defaults; the dropped rows, settings and column
values cannot come back, and the PAYG packages stay switched off.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0117_drop_reseller_payg"
down_revision: Union[str, Sequence[str], None] = "0116_merge_entry_approvals"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

logger = logging.getLogger("alembic.runtime.migration")

PROFILES = "reseller_profiles"
PLANS = "reseller_plans"
# No foreign keys run between these tables; the downgrade creates them in reverse order.
DROPPED_TABLES = (
    "reseller_charges",
    "payg_panel_snapshots",
    "shop_credit_accounts",
    "credit_events",
    "credit_statements",
    "child_price_plans",
    "reseller_billing_rates",
    "reseller_billing_transactions",
)
PLATFORM_SETTING_KEYS = (
    "billing_enabled",
    "billing_price_per_gb",
    "billing_low_balance",
    "billing_on_empty",
    "billing_tick_minutes",
    "credit_due_days",
    "credit_block_create_days",
    "credit_block_changes_days",
    "credit_block_days",
    "credit_lift_shop_ids",
)
BUTTON_SETTING_KEYS = (
    "btn_adm_payg_review",
    "btn_adm_plans_kind_res_payg",
    "btn_res_billing",
    "btn_res_child_pricing",
    "btn_style_adm_payg_review",
    "btn_style_plan_res_payg",
    "btn_style_res_billing",
    "btn_style_res_child_pricing",
)
INBOX_ALERT_KEYS = ("payg_suspended", "payg_low")


def _profile_columns() -> list[sa.Column]:
    return [
        sa.Column("child_plan_id", sa.Integer(), nullable=True),
        sa.Column("payg_baseline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("billing_mode", sa.String(16), nullable=False, server_default=sa.text("'fixed'")),
        sa.Column("billing_balance", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("billing_watermark_bytes", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("billing_low_warned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("billing_low_warned_level", sa.Integer(), nullable=True),
        sa.Column("billing_tick_issue", sa.String(32), nullable=True),
        sa.Column("billing_suspended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("billing_suspended_user_ids", sa.Text(), nullable=True),
        sa.Column("payg_wallet_linked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    ]


def _plan_columns() -> list[sa.Column]:
    return [
        sa.Column("billing_mode", sa.String(16), nullable=False, server_default=sa.text("'fixed'")),
        sa.Column("price_per_gb", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("payg_basis", sa.String(16), nullable=False, server_default=sa.text("'traffic'")),
        sa.Column("payg_charge_upfront", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("payg_user_price", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("payg_user_price_per_30d", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("payg_unlimited_price", sa.Integer(), nullable=True),
    ]


def _columns(bind: sa.Connection, table: str) -> set[str]:
    inspector = sa.inspect(bind)
    if not inspector.has_table(table):
        return set()
    return {column["name"] for column in inspector.get_columns(table)}


def _shop_id(name: str = "shop_id", **kwargs) -> sa.Column:
    return sa.Column(name, sa.Integer(), sa.ForeignKey("bot_users.id"), nullable=False, **kwargs)


def _create_reseller_charges() -> None:
    op.create_table(
        "reseller_charges",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        _shop_id(),
        sa.Column("plan_id", sa.Integer(), nullable=True),
        sa.Column("event", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("request_key", sa.String(160), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("pg_username", sa.String(128), nullable=True),
        sa.Column("bytes_charged", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("days_charged", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("user_units", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("price_per_gb", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("user_price", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_unlimited", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(191), nullable=False),
        sa.Column("panel_target", sa.Text(), nullable=True),
        sa.Column("note", sa.String(255), nullable=True),
        sa.Column("created_by", sa.String(128), nullable=True),
        sa.Column("linked_charge_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("idempotency_key", name="uq_reseller_charges_idempotency"),
    )
    op.create_index("ix_reseller_charges_shop_request", "reseller_charges", ["shop_id", "request_key"])
    op.create_index("ix_reseller_charges_shop_created", "reseller_charges", ["shop_id", "created_at"])
    op.create_index("ix_reseller_charges_status", "reseller_charges", ["status"])


def _create_payg_panel_snapshots() -> None:
    op.create_table(
        "payg_panel_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        _shop_id(),
        sa.Column("pg_user_id", sa.Integer(), nullable=False),
        sa.Column("pg_username", sa.String(128), nullable=False),
        sa.Column("data_limit", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("expire_ts", sa.BigInteger(), nullable=True),
        sa.Column("used_traffic", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("revision", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("shop_id", "pg_user_id", name="uq_payg_snapshot_user"),
    )
    op.create_index("ix_payg_panel_snapshots_shop_id", "payg_panel_snapshots", ["shop_id"])


def _create_shop_credit_accounts() -> None:
    op.create_table(
        "shop_credit_accounts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        _shop_id(unique=True),
        sa.Column("credit_limit", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("temp_limit", sa.Integer(), nullable=True),
        sa.Column("temp_limit_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default=sa.text("'active'")),
        sa.Column("alert_level", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("restriction", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def _create_credit_events() -> None:
    op.create_table(
        "credit_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        _shop_id(),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("old_value", sa.String(64), nullable=True),
        sa.Column("new_value", sa.String(64), nullable=True),
        sa.Column("actor", sa.String(128), nullable=True),
        sa.Column("note", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_credit_events_shop_id", "credit_events", ["shop_id"])


def _create_credit_statements() -> None:
    op.create_table(
        "credit_statements",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        _shop_id(),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("amount_due", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("charges_total", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("payments_total", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default=sa.text("'issued'")),
        sa.Column("notified_step", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("shop_id", "period_start", name="uq_credit_statement_period"),
    )
    op.create_index("ix_credit_statements_shop_id", "credit_statements", ["shop_id"])
    op.create_index("ix_credit_statements_status", "credit_statements", ["status"])


def _create_child_price_plans() -> None:
    op.create_table(
        "child_price_plans",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        _shop_id("owner_shop_id"),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("payg_basis", sa.String(16), nullable=False, server_default=sa.text("'traffic'")),
        sa.Column("payg_charge_upfront", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("price_per_gb", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("payg_user_price", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("payg_user_price_per_30d", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("payg_unlimited_price", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_child_price_plans_owner_shop_id", "child_price_plans", ["owner_shop_id"])


def _create_reseller_billing_rates() -> None:
    op.create_table(
        "reseller_billing_rates",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("scope_kind", sa.String(32), nullable=False, server_default=sa.text("'reseller'")),
        sa.Column("scope_key", sa.String(128), nullable=False, server_default=sa.text("''")),
        sa.Column("reseller_user_id", sa.Integer(), sa.ForeignKey("bot_users.id"), nullable=True),
        sa.Column("price_per_gb", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("scope_kind", "scope_key", "reseller_user_id", name="uq_reseller_billing_rate_scope"),
    )
    op.create_index("ix_reseller_billing_rates_scope_kind", "reseller_billing_rates", ["scope_kind"])
    op.create_index("ix_reseller_billing_rates_reseller_user_id", "reseller_billing_rates", ["reseller_user_id"])


def _create_reseller_billing_transactions() -> None:
    op.create_table(
        "reseller_billing_transactions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("reseller_user_id", sa.Integer(), sa.ForeignKey("bot_users.id"), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("balance_after", sa.Integer(), nullable=False),
        sa.Column("bytes_delta", sa.BigInteger(), nullable=True),
        sa.Column("rate_per_gb", sa.Integer(), nullable=True),
        sa.Column("watermark_after", sa.BigInteger(), nullable=True),
        sa.Column("idempotency_key", sa.String(191), nullable=False),
        sa.Column("note", sa.String(255), nullable=True),
        sa.Column("created_by", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("idempotency_key", name="uq_reseller_billing_idempotency"),
    )
    op.create_index(
        "ix_reseller_billing_transactions_reseller_user_id", "reseller_billing_transactions", ["reseller_user_id"]
    )
    op.create_index("ix_reseller_billing_transactions_kind", "reseller_billing_transactions", ["kind"])


TABLE_CREATORS: dict[str, Callable[[], None]] = {
    "reseller_charges": _create_reseller_charges,
    "payg_panel_snapshots": _create_payg_panel_snapshots,
    "shop_credit_accounts": _create_shop_credit_accounts,
    "credit_events": _create_credit_events,
    "credit_statements": _create_credit_statements,
    "child_price_plans": _create_child_price_plans,
    "reseller_billing_rates": _create_reseller_billing_rates,
    "reseller_billing_transactions": _create_reseller_billing_transactions,
}


def _log_suspended_shops(bind: sa.Connection) -> None:
    if "billing_suspended_at" not in _columns(bind, PROFILES):
        return
    shop_ids = bind.execute(
        sa.text("SELECT user_id FROM reseller_profiles WHERE billing_suspended_at IS NOT NULL ORDER BY user_id")
    ).scalars().all()
    if shop_ids:
        logger.warning(
            "PAYG removal: shops %s were suspended for an empty wallet; re-enable their panel admin and users by hand",
            list(shop_ids),
        )


def _switch_off_payg_packages(bind: sa.Connection) -> None:
    if "billing_mode" not in _columns(bind, PLANS):
        return
    bind.execute(sa.text("UPDATE reseller_plans SET is_active = false WHERE lower(billing_mode) = 'payg'"))


def _delete_keyed_rows(bind: sa.Connection, statement: str, keys: Sequence[str]) -> None:
    query = sa.text(statement).bindparams(sa.bindparam("keys", expanding=True))
    bind.execute(query, {"keys": list(keys)})


def _delete_settings(bind: sa.Connection) -> None:
    inspector = sa.inspect(bind)
    if inspector.has_table("settings"):
        _delete_keyed_rows(bind, "DELETE FROM settings WHERE key IN :keys", PLATFORM_SETTING_KEYS + BUTTON_SETTING_KEYS)
    if inspector.has_table("reseller_settings"):
        _delete_keyed_rows(bind, "DELETE FROM reseller_settings WHERE key IN :keys", BUTTON_SETTING_KEYS)
    if inspector.has_table("panel_inbox_dismissals"):
        _delete_keyed_rows(bind, "DELETE FROM panel_inbox_dismissals WHERE alert_key IN :keys", INBOX_ALERT_KEYS)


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
    _log_suspended_shops(bind)
    _switch_off_payg_packages(bind)
    _delete_settings(bind)
    inspector = sa.inspect(bind)
    for table in DROPPED_TABLES:
        if inspector.has_table(table):
            op.drop_table(table)
    _drop_columns(bind, PROFILES, _profile_columns())
    _drop_columns(bind, PLANS, _plan_columns())


def downgrade() -> None:
    bind = op.get_bind()
    _add_columns(bind, PROFILES, _profile_columns())
    _add_columns(bind, PLANS, _plan_columns())
    for table in reversed(DROPPED_TABLES):
        if not sa.inspect(bind).has_table(table):
            TABLE_CREATORS[table]()
