"""Test databases in the shape upstream PGClockBot's tests ask for, on top of ``tests/pgtest.py``.

Tests ported from upstream call ``scoped_async_engine()`` and friends. Here every call names a
schema of this run's database (see ``pgtest``): calls in one test with the same ``tables`` and
``key`` share it, a different ``key`` gives a second, separate one. ``tests/conftest.py`` starts a
new scope for every test, and pgtest drops the schemas when the module ends.

Adapted from upstream's tests/postgres_support.py (MIT); the seed helpers are unchanged.
"""

from __future__ import annotations

import unittest
from collections.abc import Iterable
from typing import Any, ClassVar

from sqlalchemy import Engine
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.db import Base
from app.db.models import BotUser
from tests.pgtest import new_schema, pg_engine, pg_sync_engine, sync_url

# Keeps add_shop_users' Telegram ids clear of the ones tests choose.
SHOP_TELEGRAM_ID_BASE = 9_000_000_000

# (key, tables) -> schema, for the test that is running now.
_scope: dict[tuple[str, bool], str] = {}


def reset_scope() -> None:
    """Forget the current test's schemas, so the next test starts on new ones."""
    _scope.clear()


def _create_tables(schema: str) -> None:
    engine = pg_sync_engine(schema=schema)
    try:
        Base.metadata.create_all(engine)
    finally:
        engine.dispose()


def _scoped_schema(*, tables: bool, key: str) -> str:
    slot = (key, tables)
    if slot not in _scope:
        schema = new_schema()
        if tables:
            _create_tables(schema)
        _scope[slot] = schema
    return _scope[slot]


def scoped_database_url(*, tables: bool = True, key: str = "") -> str:
    """A psycopg URL of the current test's schema (asyncpg cannot be pointed at a schema by URL)."""
    return sync_url(_scoped_schema(tables=tables, key=key))


def scoped_async_engine(*, tables: bool = True, key: str = "", **kwargs: Any) -> AsyncEngine:
    """An async engine on the current test's schema (app tables included by default)."""
    return pg_engine(schema=_scoped_schema(tables=tables, key=key), **kwargs)


def scoped_sync_engine(*, tables: bool = False, key: str = "", **kwargs: Any) -> Engine:
    """A sync engine on the current test's schema; empty by default, for migration tests."""
    return pg_sync_engine(schema=_scoped_schema(tables=tables, key=key), **kwargs)


def _row_key(row: Any) -> tuple[str, Any]:
    table = row.__table__
    primary = [column.name for column in table.primary_key.columns]
    if len(primary) > 1:
        return table.name, tuple(getattr(row, name, None) for name in primary)
    return table.name, getattr(row, primary[0], None)


def _row_parents(row: Any, present: set[tuple[str, Any]]) -> set[tuple[str, Any]]:
    parents = set()
    for column in row.__table__.columns:
        value = getattr(row, column.key, None) if hasattr(row, column.key) else None
        if value is None:
            continue
        for foreign_key in column.foreign_keys:
            parent = (foreign_key.column.table.name, value)
            if parent in present and parent != _row_key(row):
                parents.add(parent)
    return parents


def dependency_levels(rows: list[Any]) -> list[list[Any]]:
    """Group ORM rows so every row comes after the rows its foreign keys point at.

    Without ``relationship()`` the unit of work does not order inserts across tables (or within
    one table) by foreign keys, so a seed list with explicit ids is flushed level by level.
    Rows in a reference cycle end up last.
    """
    present = {_row_key(row) for row in rows}
    pending = {id(row): (row, _row_parents(row, present)) for row in rows}
    placed: set[tuple[str, Any]] = set()
    levels: list[list[Any]] = []
    while pending:
        ready = [row for row, parents in pending.values() if parents <= placed]
        if not ready:
            levels.append([row for row, _ in pending.values()])
            break
        levels.append(ready)
        placed |= {_row_key(row) for row in ready}
        for row in ready:
            del pending[id(row)]
    return levels


async def add_rows(session: AsyncSession, rows: Iterable[Any]) -> None:
    """``session.add_all`` for seed data, flushed in foreign-key order."""
    for level in dependency_levels(list(rows)):
        session.add_all(level)
        await session.flush()


async def add_shop_users(sessions: async_sessionmaker[AsyncSession], *shop_ids: int) -> None:
    """Insert the reseller users that shop-scoped test rows point at.

    PostgreSQL enforces foreign keys, so a row with ``reseller_id=41`` needs user 41.
    Telegram ids and referral codes are kept far from the small values tests use.
    """
    async with sessions() as session:
        session.add_all(
            BotUser(
                id=shop_id,
                telegram_id=SHOP_TELEGRAM_ID_BASE + shop_id,
                referral_code=f"test-shop-{shop_id}",
                role="reseller",
            )
            for shop_id in shop_ids
        )
        await session.commit()


class PostgresTestCase(unittest.IsolatedAsyncioTestCase):
    """Base class giving every test ``self.engine`` and ``self.Session`` on a schema of its own."""

    create_tables: ClassVar[bool] = True

    engine: AsyncEngine
    Session: async_sessionmaker[AsyncSession]

    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        schema = new_schema()
        if self.create_tables:
            _create_tables(schema)
        self.engine = pg_engine(schema=schema)
        self.addAsyncCleanup(self.engine.dispose)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
