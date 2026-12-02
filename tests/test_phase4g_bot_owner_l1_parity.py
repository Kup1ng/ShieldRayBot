"""Phase 4G — Bot Owner authorization: the Owner alone reaches owner-only and PasarGuard tools."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from contextlib import ExitStack

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import Base
import app.db.models  # noqa: F401
from app.db.models import BotUser, ResellerProfile, Role, UserService
from app.bot.auth import (
    OWNER_REQUIRED_MESSAGE,
    is_bot_owner,
    is_migrated_pg_soft_callback,
    require_bot_owner,
)
from app.services.bot_pg_catalog_pilot import authorize_bot_pg_catalog_op
from app.services.bot_pg_object_pilot import authorize_bot_pg_object_op
from app.services.bot_pg_user_pilot import authorize_bot_pg_user_op
from app.services.bot_pg_identity import (
    callback_carries_identity_tamper,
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


class Phase4GBotOwnerL1Tests(unittest.IsolatedAsyncioTestCase):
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
            telegram_id=77001,
            role=Role.ADMIN.value,
            referral_code="own4g",
        )
        session.add(owner_user)
        sticky = BotUser(
            telegram_id=77002,
            role=Role.ADMIN.value,
            referral_code="stk4g",
        )
        session.add(sticky)
        ua, pa = await self._shop(session, tid=77010, code="a4g", uname="shopa")
        ub, pb = await self._shop(session, tid=77020, code="b4g", uname="shopb")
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
            self._admin_ids(77001),
        )

    def _enter(self, patches):
        stack = ExitStack()
        for p in patches:
            stack.enter_context(p)
        return stack

    def _owner_patches(self, fake_pg):
        return (
            self._admin_ids(77001),
            patch("app.services.pasarguard.get_pg", return_value=fake_pg),
            patch(
                "app.services.pg_access.resolve_platform_pg_capabilities",
                new=AsyncMock(
                    return_value={
                        "ok": True,
                        "features": ["pg_users", "pg_nodes", "pg_templates", "pg_groups"],
                        "pg_is_owner": True,
                        "username": "env_owner",
                        "role": {"is_owner": True},
                    }
                ),
            ),
        )

    async def _shop_holds(self, session, *, shop_user, pg_user_id: int) -> None:
        customer = BotUser(
            telegram_id=800000 + pg_user_id,
            role=Role.USER.value,
            referral_code=f"c4g{pg_user_id}",
            reseller_id=shop_user.id,
        )
        session.add(customer)
        await session.flush()
        session.add(
            UserService(
                bot_user_id=customer.id,
                pg_user_id=pg_user_id,
                pg_username=f"vpn_{pg_user_id}",
                shop_id=shop_user.id,
            )
        )
        await session.commit()

    # ----- Part A -----

    async def test_1_role_admin_without_admin_ids_entry_deny(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            with self._admin_ids():
                self.assertFalse(is_bot_owner(fx.sticky, is_reseller_bot=False))
                self.assertFalse(
                    await require_bot_owner(fx.sticky, is_reseller_bot=False, notify=False)
                )

    async def test_2_role_admin_fake_web_owner_deny(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            cb = SimpleNamespace(
                data="adm:backup:create:web_owner:1:org_principal_id:1",
                answer=AsyncMock(),
            )
            with self._admin_ids():
                ok = await require_bot_owner(fx.sticky, is_reseller_bot=False, callback=cb)
            self.assertFalse(ok)
            cb.answer.assert_awaited()
            self.assertIn(OWNER_REQUIRED_MESSAGE, cb.answer.await_args.args[0])

    async def test_3_admin_ids_active_owner_allow(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            with self._admin_ids(77001):
                self.assertTrue(is_bot_owner(fx.owner_user, is_reseller_bot=False))

    async def test_4_telegram_id_outside_admin_ids_deny(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            with self._admin_ids(1):
                self.assertFalse(is_bot_owner(fx.owner_user, is_reseller_bot=False))

    async def _reply_owner_only(self, opener, fx, session) -> None:
        msg, _ = _fake_msg()
        with self._admin_ids(), patch(
            "app.services.backup.list_backups",
            side_effect=AssertionError("backup list must not run"),
        ):
            await opener(
                msg, session, fx.sticky, None, is_reseller_bot=False
            )
        self.assertTrue(msg.answer.await_count)
        text = msg.answer.await_args.args[0]
        self.assertIn("مالک", text)

    async def test_6_reply_nav_backup_owner_only(self) -> None:
        from app.bot.handlers.reply_nav import open_admin_backup_hub

        async with self.Session() as session:
            fx = await self._fixtures(session)
            await self._reply_owner_only(open_admin_backup_hub, fx, session)

    async def test_7_reply_nav_settings_owner_only(self) -> None:
        from app.bot.handlers.reply_nav import open_admin_settings_hub

        async with self.Session() as session:
            fx = await self._fixtures(session)
            msg, _ = _fake_msg()
            with self._admin_ids():
                await open_admin_settings_hub(
                    msg, session, fx.sticky, None, is_reseller_bot=False
                )
            self.assertIn("مالک", msg.answer.await_args.args[0])

    async def test_8_reply_nav_broadcast_owner_only(self) -> None:
        from app.bot.handlers.reply_nav import open_admin_broadcast_hub

        async with self.Session() as session:
            fx = await self._fixtures(session)
            msg, _ = _fake_msg()
            with self._admin_ids():
                await open_admin_broadcast_hub(
                    msg, session, fx.sticky, None, is_reseller_bot=False
                )
            self.assertIn("مالک", msg.answer.await_args.args[0])

    async def test_9_reply_nav_platform_plans_owner_only(self) -> None:
        from app.bot.handlers.reply_nav import open_admin_plans_hub

        async with self.Session() as session:
            fx = await self._fixtures(session)
            msg, _ = _fake_msg()
            with self._admin_ids():
                await open_admin_plans_hub(
                    msg, session, fx.sticky, MagicMock(), is_reseller_bot=False
                )
            self.assertIn("مالک", msg.answer.await_args.args[0])

    async def test_10_reply_nav_reseller_provisioning_owner_only(self) -> None:
        from app.bot.handlers.reply_nav import _soft_admin

        async with self.Session() as session:
            fx = await self._fixtures(session)
            msg, bubble = _fake_msg()
            with self._admin_ids(), patch(
                "app.bot.handlers.admin.adm_resellers_add",
                new=AsyncMock(side_effect=AssertionError("must not provision")),
            ):
                await _soft_admin(
                    msg,
                    session,
                    fx.sticky,
                    "adm:resellers:add",
                    None,
                    is_reseller_bot=False,
                )
            self.assertIn("مالک", msg.answer.await_args.args[0])
            self.assertEqual(bubble.edit_text.await_count, 0)

    async def test_11_reply_nav_pg_overview_owner_only(self) -> None:
        from app.bot.handlers.reply_nav import _soft_admin

        async with self.Session() as session:
            fx = await self._fixtures(session)
            msg, _ = _fake_msg()
            with self._admin_ids(), patch(
                "app.bot.handlers.admin.pg_stats",
                new=AsyncMock(side_effect=AssertionError("overview is owner-only")),
            ):
                await _soft_admin(
                    msg,
                    session,
                    fx.sticky,
                    "adm:pg:stats",
                    None,
                    is_reseller_bot=False,
                )
            self.assertIn("مالک", msg.answer.await_args.args[0])

    async def test_12_shop_bot_owner_ops_deny(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            with self._admin_ids(77001):
                self.assertFalse(is_bot_owner(fx.owner_user, is_reseller_bot=True))
            from app.bot.handlers.reply_nav import open_admin_backup_hub

            msg, _ = _fake_msg()
            await open_admin_backup_hub(
                msg, session, fx.owner_user, None, is_reseller_bot=True
            )
            self.assertIn("ربات اصلی", msg.answer.await_args.args[0])

    async def test_13_callback_tampering_deny(self) -> None:
        self.assertTrue(callback_carries_identity_tamper("adm:pg:u:1:web_owner:1"))
        async with self.Session() as session:
            fx = await self._fixtures(session)
            patches = self._shop_patches()
            with self._enter(patches):
                gate = await authorize_bot_pg_user_op(
                    session,
                    db_user=fx.ua,
                    action="read",
                    callback_data="adm:pg:u:101:org_principal_id:1",
                    pg_user_id=101,
                )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "identity_tamper")

    def test_soft_callback_classifier(self) -> None:
        self.assertTrue(is_migrated_pg_soft_callback("adm:pg:users"))
        self.assertTrue(is_migrated_pg_soft_callback("adm:pg:nodes"))
        self.assertFalse(is_migrated_pg_soft_callback("adm:backup"))
        self.assertFalse(is_migrated_pg_soft_callback("adm:pg:stats"))
        self.assertFalse(is_migrated_pg_soft_callback("adm:settings"))
        self.assertFalse(is_migrated_pg_soft_callback("adm:plans"))
        self.assertFalse(is_migrated_pg_soft_callback("adm:resellers:add"))

    def test_owner_middleware_not_on_pg_routers(self) -> None:
        src = open("app/bot/__init__.py", encoding="utf-8").read()
        self.assertIn("admin_backup.router", src)
        owner_block = src.split("owner_gate = _RequireBotOwner()")[1]
        first_loop, rest = owner_block.split(
            "# PasarGuard families: shop-bot block only", 1
        )
        self.assertNotIn("admin_pg_users.router", first_loop)
        self.assertNotIn("admin_pg_nodes.router", first_loop)
        self.assertIn("admin_pg_users.router", rest)
        self.assertIn("admin_pg_nodes.router", rest)
        self.assertIn("admin_backup.router", first_loop)
        self.assertIn("admin_settings.router", first_loop)
        self.assertIn("admin_plans.router", first_loop)

    # ----- Part B -----

    async def test_14_shop_owner_gets_no_pg_user_list(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = AsyncMock()
            fake_pg.get_users = AsyncMock(return_value={"users": []})
            patches = self._shop_patches()
            with self._enter(patches):
                gate = await authorize_bot_pg_user_op(
                    session, db_user=fx.ua, action="list", callback_data="adm:pg:users"
                )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "not_owner")
            self.assertIsNone(gate.pg_client)

            from app.bot.handlers.admin_pg_users import pg_users_list

            cb = SimpleNamespace(
                data="adm:pg:users",
                answer=AsyncMock(),
                message=SimpleNamespace(edit_text=AsyncMock(), answer=AsyncMock()),
            )
            state = SimpleNamespace(update_data=AsyncMock(), get_data=AsyncMock(return_value={}))
            with self._enter(patches):
                await pg_users_list(
                    cb, state, fx.ua, session=session, is_reseller_bot=False
                )
            cb.answer.assert_awaited()
            cb.message.edit_text.assert_not_awaited()
            fake_pg.get_users.assert_not_called()

    async def test_15_owner_cannot_open_panel_user_held_by_a_shop(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            await self._shop_holds(session, shop_user=fx.ub, pg_user_id=202)
            fake_pg = AsyncMock()
            fake_pg.get_user_by_id = AsyncMock(
                return_value={
                    "id": 202,
                    "username": "vpn_b",
                    "admin": {"username": "env_owner"},
                }
            )
            owner = self._owner_patches(fake_pg)
            with owner[0], owner[1], owner[2]:
                gate = await authorize_bot_pg_user_op(
                    session,
                    db_user=fx.owner_user,
                    action="read",
                    callback_data="adm:pg:u:202",
                    pg_user_id=202,
                )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "resource_out_of_scope")

    async def test_16_shop_owner_gets_no_node_list(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = AsyncMock()
            fake_pg.get_nodes = AsyncMock(
                return_value=[{"id": 11, "name": "n11", "admin": {"username": "env_owner"}}]
            )
            patches = self._shop_patches()
            with self._enter(patches):
                gate = await authorize_bot_pg_object_op(
                    session,
                    db_user=fx.ua,
                    kind="nodes",
                    action="list",
                    callback_data="adm:pg:nodes",
                )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "not_owner")
            fake_pg.get_nodes.assert_not_called()

    async def test_17_shop_owner_cannot_read_a_node(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = AsyncMock()
            fake_pg.get_node = AsyncMock(
                return_value={"id": 22, "name": "n22", "admin": {"username": "env_owner"}}
            )
            patches = self._shop_patches()
            with self._enter(patches):
                gate = await authorize_bot_pg_object_op(
                    session,
                    db_user=fx.ua,
                    kind="nodes",
                    action="read",
                    callback_data="adm:pg:n:22",
                    object_id=22,
                )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "not_owner")
            fake_pg.get_node.assert_not_called()

    async def test_18_shop_owner_gets_no_templates_or_groups(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = AsyncMock()
            fake_pg.get_user_templates_simple = AsyncMock(
                return_value=[{"id": 10, "name": "tpl_a"}, {"id": 20, "name": "tpl_b"}]
            )
            fake_pg.get_groups_simple = AsyncMock(
                return_value=[{"id": 1, "name": "grp_a"}, {"id": 2, "name": "grp_b"}]
            )
            patches = self._shop_patches()
            with self._enter(patches):
                tgate = await authorize_bot_pg_catalog_op(
                    session,
                    db_user=fx.ua,
                    kind="templates",
                    action="list",
                    callback_data="adm:pg:template",
                )
                ggate = await authorize_bot_pg_catalog_op(
                    session,
                    db_user=fx.ua,
                    kind="groups",
                    action="list",
                    callback_data="adm:pg:group",
                )
            self.assertFalse(tgate.allowed)
            self.assertFalse(ggate.allowed)
            self.assertEqual(tgate.reason, "not_owner")
            self.assertEqual(ggate.reason, "not_owner")
            fake_pg.get_user_templates_simple.assert_not_called()
            fake_pg.get_groups_simple.assert_not_called()

    async def test_20_shop_owner_cannot_mutate_panel_users(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = AsyncMock()
            fake_pg.get_user_by_id = AsyncMock(
                return_value={
                    "id": 101,
                    "username": "vpn_101",
                    "admin": {"username": "pg_shopa"},
                }
            )
            patches = self._shop_patches()
            with self._enter(patches):
                gate = await authorize_bot_pg_user_op(
                    session,
                    db_user=fx.ua,
                    action="delete",
                    callback_data="adm:pg:u:101:del",
                    pg_user_id=101,
                )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "not_owner")

    async def test_21_shop_owner_never_receives_a_pg_identity(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            with self._enter(self._shop_patches()):
                got = await resolve_bot_pg_family_identity(
                    db_user=fx.ua, is_reseller_bot=False, identity_tamper=False
                )
            # The patched ``get_pg`` raises if the owner client were handed out.
            self.assertEqual(got, "not_owner")

    async def test_22_shop_owner_cannot_access_backup(self) -> None:
        from app.bot.handlers.admin_backup import backup_create
        from app.bot.handlers.reply_nav import _soft_admin, open_admin_backup_hub

        async with self.Session() as session:
            fx = await self._fixtures(session)
            cb = SimpleNamespace(data="adm:backup:create", answer=AsyncMock(), message=None)
            with self._admin_ids(), patch(
                "app.services.backup.create_backup",
                side_effect=AssertionError("backup create"),
            ):
                await backup_create(cb, fx.ua, session=session)
            cb.answer.assert_awaited()
            self.assertIn(OWNER_REQUIRED_MESSAGE, cb.answer.await_args.args[0])
            msg, _ = _fake_msg()
            with self._admin_ids():
                await open_admin_backup_hub(
                    msg, session, fx.ua, None, is_reseller_bot=False
                )
                await _soft_admin(
                    msg, session, fx.ua, "adm:backup:create", None, is_reseller_bot=False
                )
            self.assertIn("مالک", msg.answer.await_args.args[0])

    async def test_23_shop_owner_cannot_access_settings(self) -> None:
        from app.bot.handlers.reply_nav import open_admin_settings_hub

        async with self.Session() as session:
            fx = await self._fixtures(session)
            msg, _ = _fake_msg()
            with self._admin_ids():
                await open_admin_settings_hub(
                    msg, session, fx.ua, None, is_reseller_bot=False
                )
            self.assertIn("مالک", msg.answer.await_args.args[0])

    async def test_24_shop_owner_cannot_access_broadcast(self) -> None:
        from app.bot.handlers.reply_nav import open_admin_broadcast_hub

        async with self.Session() as session:
            fx = await self._fixtures(session)
            msg, _ = _fake_msg()
            with self._admin_ids():
                await open_admin_broadcast_hub(
                    msg, session, fx.ua, None, is_reseller_bot=False
                )
            self.assertIn("مالک", msg.answer.await_args.args[0])

    async def test_25_shop_owner_cannot_access_platform_plans(self) -> None:
        from app.bot.handlers.reply_nav import open_admin_plans_hub

        async with self.Session() as session:
            fx = await self._fixtures(session)
            msg, _ = _fake_msg()
            with self._admin_ids():
                await open_admin_plans_hub(
                    msg, session, fx.ua, MagicMock(), is_reseller_bot=False
                )
            self.assertIn("مالک", msg.answer.await_args.args[0])

    async def test_26_pg_admin_management_is_not_a_bot_route(self) -> None:
        self.assertFalse(is_migrated_pg_soft_callback("adm:pg:admins"))
        src = open("app/bot/handlers/reply_nav.py", encoding="utf-8").read()
        self.assertNotIn("adm:pg:admins", src)

    async def test_27_shop_owner_cannot_access_platform_pg_overview(self) -> None:
        from app.bot.handlers.admin import pg_stats
        from app.bot.handlers.reply_nav import _soft_admin

        async with self.Session() as session:
            fx = await self._fixtures(session)
            cb = SimpleNamespace(data="adm:pg:stats", answer=AsyncMock(), message=None)
            with self._admin_ids(), patch(
                "app.services.pasarguard.get_pg",
                side_effect=AssertionError("overview uses owner get_pg"),
            ):
                await pg_stats(cb, fx.ua, session=session)
            cb.answer.assert_awaited()
            self.assertIn(OWNER_REQUIRED_MESSAGE, cb.answer.await_args.args[0])
            msg, _ = _fake_msg()
            with self._admin_ids():
                await _soft_admin(
                    msg, session, fx.ua, "adm:pg:stats", None, is_reseller_bot=False
                )
            self.assertIn("مالک", msg.answer.await_args.args[0])

    async def test_28_plain_user_bot_deny(self) -> None:
        async with self.Session() as session:
            await self._fixtures(session)
            l2_user = BotUser(
                telegram_id=77999,
                role=Role.USER.value,
                referral_code="l24g",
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

    async def test_29_shop_bot_pg_deny(self) -> None:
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

    async def test_30_owner_still_passes_the_pg_gate(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = AsyncMock()
            fake_pg.get_users = AsyncMock(return_value={"users": []})
            with self._admin_ids(77001), patch(
                "app.services.pasarguard.get_pg",
                return_value=fake_pg,
            ), patch(
                "app.services.pg_access.resolve_platform_pg_capabilities",
                new=AsyncMock(
                    return_value={
                        "ok": True,
                        "features": ["pg_users", "pg_nodes", "pg_templates", "pg_groups"],
                        "pg_is_owner": True,
                        "username": "env_owner",
                        "role": {"is_owner": True},
                    }
                ),
            ):
                gate = await authorize_bot_pg_user_op(
                    session,
                    db_user=fx.owner_user,
                    action="list",
                    callback_data="adm:pg:users",
                )
                self.assertTrue(gate.allowed, gate.reason)
                self.assertTrue(is_bot_owner(fx.owner_user, is_reseller_bot=False))


if __name__ == "__main__":
    unittest.main()
