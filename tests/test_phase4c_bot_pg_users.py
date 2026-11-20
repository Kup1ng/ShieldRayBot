"""Phase 4C — remaining Bot PG-user operations: Owner gate on the main bot."""

from __future__ import annotations

import unittest
from contextlib import ExitStack
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tests.reason_support import ReasonedState
from app.db import Base
import app.db.models  # noqa: F401
from app.db.models import BotUser, ResellerProfile, Role, UserService
from app.services.bot_pg_user_pilot import (
    authorize_bot_pg_user_op,
    list_scoped_pg_users,
    lookup_scoped_pg_user_by_username,
    sanitize_pg_user_write_payload,
)
from app.services.pg_access import map_pg_role_to_features
from app.services.pg_user_scope import pg_user_in_staff_scope
from app.services.platform_identity import is_explicit_owner_staff
from tests.pgtest import pg_engine


def _pg_user(uid: int, owner: str | None) -> dict:
    if owner is None:
        return {"id": uid, "username": f"vpn_{uid}"}
    return {"id": uid, "username": f"vpn_{uid}", "admin": {"username": owner}}


USERS_VIEW_ONLY = {
    "users": {
        "read": True,
        "read_simple": True,
        "create": False,
        "update": False,
        "delete": False,
        "reset_usage": False,
        "revoke_sub": False,
    }
}
USERS_CREATE = {
    "users": {
        "read": True,
        "read_simple": True,
        "create": True,
        "update": False,
        "delete": False,
    }
}
USERS_NONE = {
    "users": {
        "read": False,
        "read_simple": False,
        "create": False,
        "update": False,
        "delete": False,
    }
}


def _role(permissions: dict, *, role_id: int = 10) -> dict:
    return {"id": role_id, "name": "ignored", "is_owner": False, "permissions": permissions}


def _fake_pg(users: dict[int, dict]):
    pg = AsyncMock()

    async def _get(uid):
        row = users.get(int(uid))
        if row is None:
            raise RuntimeError("pg user missing")
        return dict(row)

    async def _list(**_kwargs):
        return {"users": [dict(u) for u in users.values()], "total": len(users)}

    async def _by_name(name):
        for u in users.values():
            if u.get("username") == name:
                return dict(u)
        raise RuntimeError("missing")

    pg.get_user_by_id = AsyncMock(side_effect=_get)
    pg.get_users = AsyncMock(side_effect=_list)
    pg.get_user_by_username = AsyncMock(side_effect=_by_name)
    pg.set_disabled_by_id = AsyncMock(side_effect=lambda uid, _d: dict(users[int(uid)]))
    pg.reset_user_by_id = AsyncMock(side_effect=lambda uid: dict(users[int(uid)]))
    pg.revoke_sub_by_id = AsyncMock(side_effect=lambda uid: dict(users[int(uid)]))
    pg.delete_user_by_id = AsyncMock(return_value=None)
    pg.create_user = AsyncMock(return_value={"id": 501, "admin": {"username": "env_owner"}})
    pg.create_user_from_template = AsyncMock(
        return_value={"id": 502, "admin": {"username": "env_owner"}}
    )
    pg.modify_user_by_id = AsyncMock(side_effect=lambda uid, _p: dict(users[int(uid)]))
    return pg


class Phase4CBotPgUsersTests(unittest.IsolatedAsyncioTestCase):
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
            telegram_id=tid, role=Role.RESELLER.value, referral_code=code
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
            telegram_id=99001, role=Role.USER.value, referral_code="own4c"
        )
        session.add(owner_user)
        ua, _pa = await self._shop(session, tid=99010, code="a4c", uname="shopa")
        ub, _pb = await self._shop(session, tid=99020, code="b4c", uname="shopb")
        stray = BotUser(
            telegram_id=99099, role=Role.ADMIN.value, referral_code="adm4c"
        )
        session.add(stray)
        await session.flush()
        for shop_user, pg_user_id in ((ua, 101), (ub, 102)):
            customer = BotUser(
                telegram_id=700000 + pg_user_id,
                role=Role.USER.value,
                referral_code=f"c4c{pg_user_id}",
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
        users = {
            101: _pg_user(101, "env_owner"),
            102: _pg_user(102, "env_owner"),
            109: _pg_user(109, None),
            1: _pg_user(1, "env_owner"),
        }
        return SimpleNamespace(
            owner_user=owner_user,
            ua=ua,
            ub=ub,
            stray=stray,
            users=users,
        )

    def _owner_caps(self, permissions: dict | None):
        """The main admin's live capabilities: a full PasarGuard owner, or a limited role."""
        if permissions is None:
            return {
                "ok": True,
                "features": ["pg_users"],
                "pg_is_owner": True,
                "username": "env_owner",
                "role": {"is_owner": True},
            }
        role = _role(permissions)
        return {
            "ok": True,
            "features": map_pg_role_to_features(role),
            "pg_is_owner": False,
            "username": "env_owner",
            "role": role,
        }

    def _patches(self, fake_pg, permissions: dict | None = None):
        return (
            patch(
                "app.services.bot_pg_user_authz.bot_pg_client_for_identity",
                return_value=(fake_pg, False),
            ),
            patch(
                "app.services.pg_quota.assert_can_mutate_owned_users",
                new=AsyncMock(return_value=None),
            ),
            patch(
                "app.services.pg_quota.assert_can_create_user",
                new=AsyncMock(return_value=None),
            ),
            patch(
                "app.config.get_settings",
                return_value=SimpleNamespace(admin_ids={99001}),
            ),
            patch(
                "app.services.pg_access.resolve_platform_pg_capabilities",
                new=AsyncMock(return_value=self._owner_caps(permissions)),
            ),
        )

    def _enter(self, patches):
        stack = ExitStack()
        for p in patches:
            stack.enter_context(p)
        return stack

    async def _auth(self, session, *, db_user, action, fake_pg, permissions=None, **kwargs):
        patches = self._patches(fake_pg, permissions)
        with self._enter(patches):
            return await authorize_bot_pg_user_op(
                session,
                db_user=db_user,
                action=action,
                **kwargs,
            )

    def test_sanitize_strips_owner_fields(self) -> None:
        cleaned = sanitize_pg_user_write_payload(
            {
                "username": "n",
                "admin": "env_owner",
                "web_owner": True,
            }
        )
        self.assertEqual(cleaned.get("username"), "n")
        self.assertNotIn("admin", cleaned)
        self.assertNotIn("org_principal_id", cleaned)
        self.assertNotIn("web_owner", cleaned)

    async def test_a_owner_list_search_mutate(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            listed = await self._auth(
                session,
                db_user=fx.owner_user,
                action="list",
                fake_pg=fake_pg,
                callback_data="adm:pg:users",
            )
            self.assertTrue(listed.allowed, listed.reason)
            self.assertEqual(listed.resolution.channel, "owner")
            rows, _ = await list_scoped_pg_users(listed)
            self.assertEqual({int(u["id"]) for u in rows}, {109, 1})
            reset = await self._auth(
                session,
                db_user=fx.owner_user,
                action="reset",
                fake_pg=fake_pg,
                callback_data="adm:pg:reset:109",
            )
            self.assertTrue(reset.allowed, reset.reason)
            self.assertTrue(is_explicit_owner_staff(reset.staff))

    async def test_b_owner_list_hides_panel_users_held_by_shops(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            listed = await self._auth(
                session,
                db_user=fx.owner_user,
                action="list",
                fake_pg=fake_pg,
                callback_data="adm:pg:users",
            )
            self.assertTrue(listed.allowed, listed.reason)
            rows, _ = await list_scoped_pg_users(listed)
            ids = {int(u["id"]) for u in rows}
            self.assertIn(109, ids)
            self.assertNotIn(101, ids)
            self.assertNotIn(102, ids)
            hit = await lookup_scoped_pg_user_by_username(listed, "vpn_109")
            self.assertIsNotNone(hit)
            for held in ("vpn_101", "vpn_102"):
                self.assertIsNone(await lookup_scoped_pg_user_by_username(listed, held))

    async def test_c_shop_owner_gets_no_panel_user_list(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            listed = await self._auth(
                session,
                db_user=fx.ua,
                action="list",
                fake_pg=fake_pg,
                callback_data="adm:pg:users",
            )
            self.assertFalse(listed.allowed)
            self.assertEqual(listed.reason, "not_owner")
            self.assertIsNone(listed.pg_client)
            fake_pg.get_users.assert_not_called()

    async def test_d_shop_owner_cannot_create_panel_users(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            for _ in range(2):
                gate = await self._auth(
                    session,
                    db_user=fx.ua,
                    action="create",
                    fake_pg=fake_pg,
                    callback_data="adm:pg:create",
                )
                self.assertFalse(gate.allowed)
                self.assertEqual(gate.reason, "not_owner")
                self.assertIsNone(gate.pg_client)
                self.assertIsNone(gate.staff)
            fake_pg.create_user.assert_not_called()

    async def test_f_g_owner_edit_unheld_vs_shop_held(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            unheld = await self._auth(
                session,
                db_user=fx.owner_user,
                action="update",
                fake_pg=fake_pg,
                callback_data="adm:pg:u:109:edit",
            )
            held = await self._auth(
                session,
                db_user=fx.owner_user,
                action="update",
                fake_pg=fake_pg,
                callback_data="adm:pg:u:102:edit",
            )
            self.assertTrue(unheld.allowed, unheld.reason)
            self.assertFalse(held.allowed)
            self.assertEqual(held.reason, "resource_out_of_scope")

    async def test_h_reset_owner_allow_shop_held_and_shop_owner_deny(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            shop_owner = await self._auth(
                session,
                db_user=fx.ua,
                action="reset",
                fake_pg=fake_pg,
                callback_data="adm:pg:reset:101",
            )
            held = await self._auth(
                session,
                db_user=fx.owner_user,
                action="reset",
                fake_pg=fake_pg,
                callback_data="adm:pg:reset:101",
            )
            allow = await self._auth(
                session,
                db_user=fx.owner_user,
                action="reset",
                fake_pg=fake_pg,
                callback_data="adm:pg:reset:109",
            )
            self.assertFalse(shop_owner.allowed)
            self.assertEqual(shop_owner.reason, "not_owner")
            self.assertFalse(held.allowed)
            self.assertEqual(held.reason, "resource_out_of_scope")
            self.assertTrue(allow.allowed, allow.reason)

    async def test_i_enable_revoke_delete(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            en = await self._auth(
                session,
                db_user=fx.owner_user,
                action="enable",
                fake_pg=fake_pg,
                callback_data="adm:pg:en:109",
            )
            rev_ok = await self._auth(
                session,
                db_user=fx.owner_user,
                action="revoke",
                fake_pg=fake_pg,
                callback_data="adm:pg:rev:109",
            )
            held_del = await self._auth(
                session,
                db_user=fx.owner_user,
                action="delete",
                fake_pg=fake_pg,
                callback_data="adm:pg:u:102:del",
            )
            own_del = await self._auth(
                session,
                db_user=fx.owner_user,
                action="delete",
                fake_pg=fake_pg,
                callback_data="adm:pg:u:109:del",
            )
            self.assertTrue(en.allowed, en.reason)
            self.assertTrue(rev_ok.allowed, rev_ok.reason)
            self.assertFalse(held_del.allowed)
            self.assertEqual(held_del.reason, "resource_out_of_scope")
            self.assertTrue(own_del.allowed, own_del.reason)

    async def test_j_limited_main_admin_follows_its_own_panel_rights(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)

            async def attempt(action: str, permissions: dict, data: str):
                return await self._auth(
                    session,
                    db_user=fx.owner_user,
                    action=action,
                    fake_pg=fake_pg,
                    permissions=permissions,
                    callback_data=data,
                )

            self.assertFalse((await attempt("list", USERS_NONE, "adm:pg:users")).allowed)
            self.assertFalse((await attempt("create", USERS_VIEW_ONLY, "adm:pg:create")).allowed)
            self.assertTrue((await attempt("create", USERS_CREATE, "adm:pg:create")).allowed)
            denied = await attempt("update", USERS_VIEW_ONLY, "adm:pg:u:1:edit")
            self.assertEqual(denied.reason, "pg_permission_denied")

    async def test_k_pg_outage_denies(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = AsyncMock()
            fake_pg.get_user_by_id = AsyncMock(side_effect=RuntimeError("down"))
            gate = await self._auth(
                session,
                db_user=fx.owner_user,
                action="enable",
                fake_pg=fake_pg,
                callback_data="adm:pg:en:109",
            )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "pg_outage")

    async def test_l_unknown_ownership_denies_username_scoped_staff(self) -> None:
        # A username-scoped (non-owner) admin never reaches a panel user whose admin is unknown.
        staff_scoped = {"pg_admin_username": "pg_a1", "pg_is_owner": False}
        self.assertFalse(pg_user_in_staff_scope(_pg_user(109, None), staff_scoped))
        self.assertFalse(pg_user_in_staff_scope(_pg_user(101, "env_owner"), staff_scoped))
        self.assertTrue(pg_user_in_staff_scope(_pg_user(7, "pg_a1"), staff_scoped))

    async def test_m_callback_tamper_denies(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            cases = [
                ("list", "adm:pg:users:org_principal_id=1"),
                ("create", "adm:pg:create:parent_id=1"),
                ("reset", "adm:pg:reset:101:org_depth=0"),
                ("delete", "adm:pg:u:101:del:web_owner=1"),
                ("update", "adm:pg:u:101:edit:pg_username=env_owner"),
                ("enable", "adm:pg:en:101:pg_admin=env_owner"),
            ]
            for action, data in cases:
                gate = await self._auth(
                    session,
                    db_user=fx.ua,
                    action=action,  # type: ignore[arg-type]
                    fake_pg=fake_pg,
                    callback_data=data,
                )
                self.assertFalse(gate.allowed, data)
                self.assertEqual(gate.reason, "identity_tamper", data)

    async def test_n_admin_role_without_admin_ids_entry_denies(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            gate = await self._auth(
                session,
                db_user=fx.stray,
                action="list",
                fake_pg=fake_pg,
                callback_data="adm:pg:users",
            )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "not_owner")

    async def test_o_shop_bot_denies(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            gate = await self._auth(
                session,
                db_user=fx.ua,
                action="list",
                fake_pg=fake_pg,
                callback_data="adm:pg:users",
                is_reseller_bot=True,
            )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "shop_bot_isolated")

    async def test_p_role_admin_alone_not_owner(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            gate = await self._auth(
                session,
                db_user=fx.stray,
                action="list",
                fake_pg=fake_pg,
                callback_data="adm:pg:users",
            )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "not_owner")

    async def test_q_detail_disable_still_work(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            read = await self._auth(
                session,
                db_user=fx.owner_user,
                action="read",
                fake_pg=fake_pg,
                callback_data="adm:pg:u:109",
            )
            dis = await self._auth(
                session,
                db_user=fx.owner_user,
                action="disable",
                fake_pg=fake_pg,
                callback_data="adm:pg:dis:109",
            )
            self.assertTrue(read.allowed, read.reason)
            self.assertTrue(dis.allowed, dis.reason)

    async def test_handler_list_and_reset(self) -> None:
        import app.bot.handlers.admin_pg_users as mod

        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            cb = SimpleNamespace(data="adm:pg:users", answer=AsyncMock(), message=MagicMock())
            state = AsyncMock()
            state.update_data = AsyncMock()
            patches = self._patches(fake_pg)
            with self._enter(patches), patch.object(
                mod, "_render_users_list", new=AsyncMock()
            ) as render:
                await mod.pg_users_list(cb, state, fx.owner_user, session=session)
            render.assert_awaited_once()

            cb_r = SimpleNamespace(data="adm:pg:reset:109", answer=AsyncMock(), message=None)
            with self._enter(patches):
                await mod.pg_reset(cb_r, db_user=fx.owner_user, session=session, state=ReasonedState(cb_r.data))
            fake_pg.reset_user_by_id.assert_awaited_once_with(109)

            cb_f = SimpleNamespace(data="adm:pg:reset:102", answer=AsyncMock(), message=None)
            fake_pg.reset_user_by_id.reset_mock()
            with self._enter(patches):
                await mod.pg_reset(cb_f, db_user=fx.owner_user, session=session, state=ReasonedState(cb_f.data))
            fake_pg.reset_user_by_id.assert_not_called()

if __name__ == "__main__":
    unittest.main()
