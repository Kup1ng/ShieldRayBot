"""The platform Owner's bot lists and opens platform panel users only; a shop's customers stay in the web panel.

Every shop delivers under the main panel admin, so a shop's panel users are told apart by the
shop's service rows in the database, not by the panel admin that owns them.
"""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db import Base
from app.db.models import BotUser, UserService
from app.services.bot_pg_user_authz import (
    BotPgUserGate,
    list_scoped_pg_users,
    lookup_scoped_pg_user_by_username,
    shop_service_panel_ids,
)
from tests.pgtest import pg_engine

SHOP = 5
OWNER_USER = {"id": 1, "username": "mine", "admin": {"username": "owner"}}
SHOP_USER = {"id": 2, "username": "theirs", "admin": {"username": "owner"}}
UNSOLD_USER = {"id": 3, "username": "outside", "admin": {"username": "owner"}}
BY_NAME = {u["username"]: u for u in (OWNER_USER, SHOP_USER, UNSOLD_USER)}


class OwnerBotShopUsersTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.session = async_sessionmaker(self.engine, expire_on_commit=False)()
        self.session.add_all([
            BotUser(id=10, telegram_id=110, referral_code="buyer", role="user"),
            BotUser(id=SHOP, telegram_id=105, referral_code="shop", role="reseller"),
        ])
        await self.session.flush()
        self.session.add_all([
            UserService(id=1, bot_user_id=10, pg_user_id=1, pg_username="mine", shop_id=None),
            UserService(id=2, bot_user_id=10, pg_user_id=2, pg_username="theirs", shop_id=SHOP),
        ])
        await self.session.commit()

    async def asyncTearDown(self) -> None:
        await self.session.close()
        await self.engine.dispose()

    def gate(self, *, hide: bool = True, with_session: bool = True) -> BotPgUserGate:
        client = AsyncMock()
        client.get_users.return_value = {"users": [OWNER_USER, SHOP_USER, UNSOLD_USER], "total": 3}
        client.get_user_by_username.side_effect = BY_NAME.get
        return BotPgUserGate(
            allowed=True, reason="ok", user_message="", staff={"role": "admin"}, pg_client=client,
            hide_shop_services=hide, session=self.session if with_session else None,
        )

    async def test_list_excludes_users_a_shops_service_holds(self) -> None:
        users, total = await list_scoped_pg_users(self.gate())
        self.assertEqual([u["id"] for u in users], [1, 3])
        self.assertIsNone(total, "a filtered page does not claim the panel's total")

    async def test_search_by_exact_username_does_not_reveal_a_shop_user(self) -> None:
        gate = self.gate()
        self.assertIsNone(await lookup_scoped_pg_user_by_username(gate, "theirs"))
        self.assertEqual((await lookup_scoped_pg_user_by_username(gate, "mine"))["id"], 1)
        self.assertEqual((await lookup_scoped_pg_user_by_username(gate, "outside"))["id"], 3)

    async def test_without_a_session_the_hiding_fails_closed(self) -> None:
        gate = self.gate(with_session=False)
        self.assertEqual((await list_scoped_pg_users(gate))[0], [])
        self.assertIsNone(await lookup_scoped_pg_user_by_username(gate, "mine"))

    async def test_a_gate_that_does_not_hide_shows_every_user(self) -> None:
        users, _ = await list_scoped_pg_users(self.gate(hide=False))
        self.assertEqual([u["id"] for u in users], [1, 2, 3])

    async def test_shop_service_panel_ids_reads_only_valid_ids_held_by_a_shop(self) -> None:
        self.assertEqual(await shop_service_panel_ids(self.session, [1, 2, 3]), frozenset({2}))
        self.assertEqual(await shop_service_panel_ids(self.session, [True, -2, 0]), frozenset())
        self.assertEqual(await shop_service_panel_ids(self.session, []), frozenset())
