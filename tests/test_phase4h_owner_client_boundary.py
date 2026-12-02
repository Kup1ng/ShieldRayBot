"""Phase 4H — the Owner alone receives the main panel client; a shop owner never does."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from contextlib import ExitStack

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import Base
import app.db.models  # noqa: F401
from app.db.models import BotUser, ResellerProfile, Role
from app.bot.auth import (
    OWNER_REQUIRED_MESSAGE,
    is_bot_owner,
    is_migrated_pg_soft_callback,
)
from app.services.bot_pg_catalog_pilot import authorize_bot_pg_catalog_op
from app.services.bot_pg_object_pilot import authorize_bot_pg_object_op
from app.services.bot_pg_user_pilot import authorize_bot_pg_user_op
from app.services.bot_pg_identity import (
    bot_pg_client_for_identity,
    resolve_bot_pg_family_identity,
)
from tests.pgtest import pg_engine


def _fake_msg():
    bubble = SimpleNamespace(
        edit_text=AsyncMock(),
        from_user=SimpleNamespace(id=1),
        bot=SimpleNamespace(),
    )
    msg = SimpleNamespace(
        answer=AsyncMock(return_value=bubble),
        from_user=SimpleNamespace(id=1),
        bot=SimpleNamespace(),
        text="x",
        edit_text=AsyncMock(),
    )
    return msg, bubble


class Phase4HOwnerClientBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(
            self.engine, expire_on_commit=False, class_=AsyncSession
        )

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def _shop(self, session, *, tid: int, code: str, uname: str):
        user = BotUser(
            telegram_id=tid,
            role=Role.RESELLER.value,
            referral_code=code,
        )
        session.add(user)
        await session.flush()
        profile = ResellerProfile(
            user_id=user.id,
            is_active=True,
            web_username=uname,
            web_password_hash="x" * 24,
            setup_completed_at=datetime.now(timezone.utc),
        )
        session.add(profile)
        await session.flush()
        return user, profile

    async def _fixtures(self, session):
        owner_user = BotUser(
            telegram_id=88001,
            role=Role.ADMIN.value,
            referral_code="own4h",
        )
        session.add(owner_user)
        sticky = BotUser(
            telegram_id=88002,
            role=Role.ADMIN.value,
            referral_code="stk4h",
        )
        session.add(sticky)
        ua, pa = await self._shop(session, tid=88010, code="a4h", uname="shopa")
        ub, pb = await self._shop(session, tid=88020, code="b4h", uname="shopb")
        await session.commit()
        return SimpleNamespace(
            owner_user=owner_user,
            sticky=sticky,
            ua=ua,
            pa=pa,
            ub=ub,
            pb=pb,
        )

    def _admin_ids(self, *ids: int):
        return patch(
            "app.config.get_settings",
            return_value=SimpleNamespace(admin_ids=set(ids)),
        )

    def _shop_patches(self):
        """A shop owner context: the Owner's panel client must never be handed out."""
        return (
            patch(
                "app.services.pasarguard.get_pg",
                side_effect=AssertionError("a shop owner must not use Owner get_pg()"),
            ),
            self._admin_ids(88001),
        )

    def _enter(self, patches):
        stack = ExitStack()
        for p in patches:
            stack.enter_context(p)
        return stack

    def _assert_owner_denied(self, cb) -> None:
        cb.answer.assert_awaited()
        self.assertIn(OWNER_REQUIRED_MESSAGE, cb.answer.await_args.args[0])

    # ----- 1 / 6 remaining Owner-only handlers -----

    async def test_1_shop_owner_cannot_reach_owner_only_handlers(self) -> None:
        from app.bot.handlers.admin import adm_resellers_add
        from app.bot.handlers.admin_backup import backup_create
        from app.bot.handlers.admin_plans import trial_pick_tpl
        from app.bot.handlers.admin_settings import settings_sub
        from app.bot.handlers.reply_nav import (
            _soft_admin,
            open_admin_backup_hub,
            open_admin_broadcast_hub,
            open_admin_plans_hub,
            open_admin_settings_hub,
        )

        async with self.Session() as session:
            fx = await self._fixtures(session)
            patches = self._shop_patches()

            cb = SimpleNamespace(data="adm:backup:create", answer=AsyncMock(), message=None)
            with self._enter(patches):
                await backup_create(cb, fx.ua, session=session)
            self._assert_owner_denied(cb)

            cb = SimpleNamespace(data="adm:plans:trial:tpl", answer=AsyncMock(), message=None)
            with self._enter(patches):
                await trial_pick_tpl(cb, fx.ua, session=session)
            self._assert_owner_denied(cb)

            cb = SimpleNamespace(data="adm:st:sub:service:custom", answer=AsyncMock(), message=None)
            with self._enter(patches):
                await settings_sub(cb, session, fx.ua)
            self._assert_owner_denied(cb)

            cb = SimpleNamespace(data="adm:resellers:add", answer=AsyncMock(), message=None)
            with self._enter(patches):
                await adm_resellers_add(
                    cb, MagicMock(), fx.ua, session=session
                )
            self._assert_owner_denied(cb)

            msg, _ = _fake_msg()
            with self._enter(patches):
                await open_admin_backup_hub(
                    msg, session, fx.ua, None, is_reseller_bot=False
                )
                await open_admin_settings_hub(
                    msg, session, fx.ua, None, is_reseller_bot=False
                )
                await open_admin_broadcast_hub(
                    msg, session, fx.ua, None, is_reseller_bot=False
                )
                await open_admin_plans_hub(
                    msg, session, fx.ua, MagicMock(), is_reseller_bot=False
                )
                await _soft_admin(
                    msg, session, fx.ua, "adm:backup:create", None, is_reseller_bot=False
                )
            self.assertIn("مالک", msg.answer.await_args.args[0])

        self.assertFalse(is_migrated_pg_soft_callback("adm:backup"))
        self.assertFalse(is_migrated_pg_soft_callback("adm:settings"))
        self.assertFalse(is_migrated_pg_soft_callback("adm:plans"))
        self.assertFalse(is_migrated_pg_soft_callback("adm:resellers:add"))

    # ----- 2 a shop owner never gets the Owner client -----

    async def test_2_shop_owner_never_receives_a_pg_identity(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            with self._enter(self._shop_patches()):
                got = await resolve_bot_pg_family_identity(
                    db_user=fx.ua, is_reseller_bot=False, identity_tamper=False
                )
            # The patched ``get_pg`` raises if the owner client were handed out.
            self.assertEqual(got, "not_owner")

    # ----- 3 platform PG overview -----

    async def test_3_shop_owner_cannot_reach_platform_pg_overview(self) -> None:
        from app.bot.handlers.admin import pg_stats
        from app.bot.handlers.reply_nav import _soft_admin

        async with self.Session() as session:
            fx = await self._fixtures(session)
            cb = SimpleNamespace(data="adm:pg:stats", answer=AsyncMock(), message=None)
            patches = self._shop_patches()
            with self._enter(patches):
                await pg_stats(cb, fx.ua, session=session)
            self._assert_owner_denied(cb)
            msg, _ = _fake_msg()
            with self._enter(patches):
                await _soft_admin(
                    msg, session, fx.ua, "adm:pg:stats", None, is_reseller_bot=False
                )
            self.assertIn("مالک", msg.answer.await_args.args[0])
        self.assertFalse(is_migrated_pg_soft_callback("adm:pg:stats"))

    # ----- 4 platform plan / role picker -----

    async def test_4_shop_owner_cannot_reach_platform_plan_role_picker(self) -> None:
        from app.bot.handlers.admin_plans import trial_pick_grp, trial_pick_tpl
        from app.bot.handlers.reply_nav import _soft_admin, open_admin_plans_hub

        async with self.Session() as session:
            fx = await self._fixtures(session)
            patches = self._shop_patches()
            cb = SimpleNamespace(data="adm:plans:trial:tpl", answer=AsyncMock(), message=None)
            with self._enter(patches):
                await trial_pick_tpl(cb, fx.ua, session=session)
            self._assert_owner_denied(cb)

            cb = SimpleNamespace(data="adm:plans:trial:grp", answer=AsyncMock(), message=None)
            state = SimpleNamespace(update_data=AsyncMock(), get_data=AsyncMock(return_value={}))
            with self._enter(patches):
                await trial_pick_grp(cb, state, session, fx.ua)
            self._assert_owner_denied(cb)

            msg, _ = _fake_msg()
            with self._enter(patches):
                await open_admin_plans_hub(
                    msg, session, fx.ua, MagicMock(), is_reseller_bot=False
                )
                await _soft_admin(
                    msg, session, fx.ua, "adm:plans", None, is_reseller_bot=False
                )
            self.assertIn("مالک", msg.answer.await_args.args[0])

        self.assertFalse(is_migrated_pg_soft_callback("adm:plans:trial:tpl"))
        self.assertFalse(is_migrated_pg_soft_callback("adm:plans:trial:grp"))
        self.assertFalse(is_migrated_pg_soft_callback("adm:resplan:add:setrole"))

    # ----- 5 reseller provisioning -----

    async def test_5_shop_owner_cannot_reach_reseller_provisioning(self) -> None:
        from app.bot.handlers.admin import adm_resellers_add, make_res
        from app.bot.handlers.reply_nav import _soft_admin

        async with self.Session() as session:
            fx = await self._fixtures(session)
            patches = self._shop_patches()
            cb = SimpleNamespace(data="adm:resellers:add", answer=AsyncMock(), message=None)
            with self._enter(patches), patch(
                "app.services.resellers.provision_reseller",
                side_effect=AssertionError("provision must not run"),
            ):
                await adm_resellers_add(cb, MagicMock(), fx.ua, session=session)
            self._assert_owner_denied(cb)

            msg, _ = _fake_msg()
            msg.text = "123456789 15"
            state = SimpleNamespace(clear=AsyncMock(), set_state=AsyncMock())
            with self._enter(patches), patch(
                "app.services.resellers.provision_reseller",
                side_effect=AssertionError("provision must not run"),
            ):
                await make_res(msg, state, session, fx.ua)
            self.assertTrue(msg.answer.await_count)
            self.assertIn("مالک", msg.answer.await_args.args[0])

            msg, _ = _fake_msg()
            with self._enter(patches):
                await _soft_admin(
                    msg, session, fx.ua, "adm:resellers:add", None, is_reseller_bot=False
                )
            self.assertIn("مالک", msg.answer.await_args.args[0])

    # ----- 6 backup / settings / broadcast (explicit) -----

    async def test_6_shop_owner_cannot_reach_backup_settings_broadcast(self) -> None:
        from app.bot.handlers.admin_backup import backup_create
        from app.bot.handlers.reply_nav import (
            open_admin_backup_hub,
            open_admin_broadcast_hub,
            open_admin_settings_hub,
        )

        async with self.Session() as session:
            fx = await self._fixtures(session)
            patches = self._shop_patches()
            cb = SimpleNamespace(data="adm:backup:create", answer=AsyncMock(), message=None)
            with self._enter(patches), patch(
                "app.services.backup.create_backup",
                side_effect=AssertionError("backup create"),
            ):
                await backup_create(cb, fx.ua, session=session)
            self._assert_owner_denied(cb)

            msg, _ = _fake_msg()
            with self._enter(patches):
                await open_admin_backup_hub(
                    msg, session, fx.ua, None, is_reseller_bot=False
                )
                await open_admin_settings_hub(
                    msg, session, fx.ua, None, is_reseller_bot=False
                )
                await open_admin_broadcast_hub(
                    msg, session, fx.ua, None, is_reseller_bot=False
                )
            self.assertIn("مالک", msg.answer.await_args.args[0])

    # ----- 7 Owner still Owner get_pg -----

    async def test_7_owner_still_receives_owner_get_pg(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            owner_pg = object()
            with self._admin_ids(88001), patch(
                "app.services.pasarguard.get_pg",
                return_value=owner_pg,
            ), patch(
                "app.services.pg_access.resolve_platform_pg_capabilities",
                new=AsyncMock(
                    return_value={
                        "ok": True,
                        "features": ["pg_users"],
                        "pg_is_owner": True,
                        "username": "env_owner",
                        "role": {"is_owner": True},
                    }
                ),
            ):
                identity = await resolve_bot_pg_family_identity(
                    db_user=fx.owner_user, is_reseller_bot=False, identity_tamper=False
                )
                self.assertNotIsInstance(identity, str)
                client, as_owner = bot_pg_client_for_identity(identity)
                self.assertTrue(is_bot_owner(fx.owner_user, is_reseller_bot=False))
            self.assertIs(client, owner_pg)
            self.assertTrue(as_owner)

    # ----- 8 migrated families still own client -----

    async def test_8_shop_owner_is_denied_every_migrated_pg_family(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = AsyncMock()
            fake_pg.get_users = AsyncMock(return_value={"users": []})
            fake_pg.get_nodes = AsyncMock(return_value=[])
            fake_pg.get_user_templates_simple = AsyncMock(return_value=[])
            fake_pg.get_groups_simple = AsyncMock(return_value=[])
            patches = self._shop_patches()
            with self._enter(patches):
                ugate = await authorize_bot_pg_user_op(
                    session, db_user=fx.ua, action="list", callback_data="adm:pg:users"
                )
                ngate = await authorize_bot_pg_object_op(
                    session,
                    db_user=fx.ua,
                    kind="nodes",
                    action="list",
                    callback_data="adm:pg:nodes",
                )
                tgate = await authorize_bot_pg_catalog_op(
                    session,
                    db_user=fx.ua,
                    kind="templates",
                    action="list",
                    callback_data="adm:pg:template",
                )
            for gate in (ugate, ngate, tgate):
                self.assertFalse(gate.allowed)
                self.assertEqual(gate.reason, "not_owner")
                self.assertIsNone(gate.pg_client)
            fake_pg.get_users.assert_not_called()
            fake_pg.get_nodes.assert_not_called()
            fake_pg.get_user_templates_simple.assert_not_called()

    # ----- 11 shop bot isolated -----

    async def test_11_shop_bot_remains_isolated(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            patches = self._shop_patches()
            with self._enter(patches):
                gate = await authorize_bot_pg_user_op(
                    session,
                    db_user=fx.ua,
                    action="list",
                    callback_data="adm:pg:users",
                    is_reseller_bot=True,
                )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "shop_bot_isolated")

    # ----- 12 L2 Bot DENY -----

    async def test_12_plain_user_remains_denied(self) -> None:
        async with self.Session() as session:
            await self._fixtures(session)
            l2_user = BotUser(
                telegram_id=88999,
                role=Role.USER.value,
                referral_code="l24h",
            )
            session.add(l2_user)
            await session.commit()
            patches = self._shop_patches()
            with self._enter(patches):
                gate = await authorize_bot_pg_user_op(
                    session,
                    db_user=l2_user,
                    action="list",
                    callback_data="adm:pg:users",
                )
            self.assertFalse(gate.allowed)
            from app.bot.handlers.reply_nav import open_pg_home

            msg, _ = _fake_msg()
            with self._enter(patches):
                await open_pg_home(
                    msg, session, l2_user, None, is_reseller_bot=False
                )
            self.assertTrue(msg.answer.await_count)


if __name__ == "__main__":
    unittest.main()
