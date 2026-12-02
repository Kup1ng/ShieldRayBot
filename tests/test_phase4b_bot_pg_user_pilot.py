"""Phase 4B — Bot PG-user card/disable authorization pilot (Owner on the main bot only)."""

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
    callback_carries_identity_tamper,
    parse_pg_user_callback_id,
)
from app.services.pg_access import map_pg_role_to_features
from app.services.pg_user_scope import pg_user_in_staff_scope
from app.services.platform_identity import is_explicit_owner_staff
from tests.pgtest import pg_engine


def _pg_user(uid: int, owner: str) -> dict:
    return {"id": uid, "username": f"vpn_{uid}", "admin": {"username": owner}}


USERS_VIEW_ONLY = {
    "users": {
        "read": True,
        "read_simple": True,
        "create": False,
        "update": False,
        "delete": False,
    }
}


def _role(permissions: dict, *, role_id: int = 10, is_owner: bool = False) -> dict:
    return {
        "id": role_id,
        "name": "ignored",
        "is_owner": is_owner,
        "permissions": permissions,
    }


def _fake_pg(users: dict[int, dict]):
    pg = AsyncMock()

    async def _get(uid):
        row = users.get(int(uid))
        if row is None:
            raise RuntimeError("pg user missing")
        return dict(row)

    pg.get_user_by_id = AsyncMock(side_effect=_get)
    pg.set_disabled_by_id = AsyncMock(side_effect=lambda uid, _d: dict(users[int(uid)]))
    return pg


class Phase4BBotPgUserPilotTests(unittest.IsolatedAsyncioTestCase):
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
            telegram_id=99001,
            role=Role.USER.value,
            referral_code="own4b",
        )
        session.add(owner_user)
        ua, pa = await self._shop(session, tid=99010, code="a4b", uname="shopa")
        ub, pb = await self._shop(session, tid=99020, code="b4b", uname="shopb")
        stray = BotUser(
            telegram_id=99099,
            role=Role.ADMIN.value,
            referral_code="adm4b",
        )
        session.add(stray)
        await session.commit()
        users = {
            101: _pg_user(101, "pg_shopa"),
            102: _pg_user(102, "pg_shopb"),
            201: _pg_user(201, "pg_a1"),
            202: _pg_user(202, "pg_a2"),
            301: _pg_user(301, "pg_b1"),
            1: _pg_user(1, "env_owner"),
        }
        return SimpleNamespace(
            owner_user=owner_user,
            ua=ua,
            pa=pa,
            ub=ub,
            pb=pb,
            stray=stray,
            users=users,
        )

    async def _shop_holds(self, session, *, shop_user, pg_user_id: int) -> None:
        """A customer service row of this shop holds the panel user."""
        customer = BotUser(
            telegram_id=700000 + pg_user_id,
            role=Role.USER.value,
            referral_code=f"c4b{pg_user_id}",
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

    def _owner_patches(self, fake_pg, permissions: dict | None = None):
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

    async def _auth(
        self,
        session,
        *,
        db_user,
        action: str,
        uid: int,
        fake_pg,
        permissions: dict | None = None,
        is_reseller_bot: bool = False,
        callback_data: str | None = None,
    ):
        kind = "read" if action == "read" else "disable"
        data = callback_data or (
            f"adm:pg:u:{uid}" if kind == "read" else f"adm:pg:dis:{uid}"
        )
        patches = self._owner_patches(fake_pg, permissions)
        with self._enter(patches):
            return await authorize_bot_pg_user_op(
                session,
                db_user=db_user,
                action=action,  # type: ignore[arg-type]
                callback_data=data,
                is_reseller_bot=is_reseller_bot,
            )

    def test_callback_parsers_reject_extra_fields(self) -> None:
        self.assertEqual(parse_pg_user_callback_id("adm:pg:u:9", kind="read"), 9)
        self.assertIsNone(
            parse_pg_user_callback_id("adm:pg:u:9:org_principal_id=1", kind="read")
        )
        self.assertEqual(parse_pg_user_callback_id("adm:pg:dis:7", kind="disable"), 7)
        self.assertIsNone(
            parse_pg_user_callback_id("adm:pg:dis:7:depth=0", kind="disable")
        )
        self.assertTrue(callback_carries_identity_tamper("adm:pg:dis:7:pg_username=x"))
        self.assertTrue(callback_carries_identity_tamper("adm:pg:u:1:org_depth=0"))
        self.assertFalse(callback_carries_identity_tamper("adm:pg:u:1"))

    async def test_owner_read_via_explicit_owner_marker(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            gate = await self._auth(
                session,
                db_user=fx.owner_user,
                action="read",
                uid=101,
                fake_pg=fake_pg,
            )
            self.assertTrue(gate.allowed, gate.reason)
            self.assertEqual(gate.resolution.channel, "owner")
            self.assertTrue(is_explicit_owner_staff(gate.staff))

    async def test_owner_reads_panel_user_no_shop_holds(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            gate = await self._auth(
                session,
                db_user=fx.owner_user,
                action="read",
                uid=101,
                fake_pg=fake_pg,
            )
            self.assertTrue(gate.allowed, gate.reason)
            self.assertTrue(gate.hide_shop_services)
            self.assertTrue(is_explicit_owner_staff(gate.staff))

    async def test_owner_cannot_open_panel_user_held_by_a_shop(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            await self._shop_holds(session, shop_user=fx.ub, pg_user_id=102)
            fake_pg = _fake_pg(fx.users)
            read = await self._auth(
                session,
                db_user=fx.owner_user,
                action="read",
                uid=102,
                fake_pg=fake_pg,
            )
            disable = await self._auth(
                session,
                db_user=fx.owner_user,
                action="disable",
                uid=102,
                fake_pg=fake_pg,
            )
            self.assertFalse(read.allowed)
            self.assertEqual(read.reason, "resource_out_of_scope")
            self.assertFalse(disable.allowed)
            self.assertEqual(disable.reason, "resource_out_of_scope")
            fake_pg.set_disabled_by_id.assert_not_called()
            # A panel user no shop holds stays reachable for the owner.
            own = await self._auth(
                session,
                db_user=fx.owner_user,
                action="read",
                uid=101,
                fake_pg=fake_pg,
            )
            self.assertTrue(own.allowed, own.reason)

    async def test_non_owner_admin_role_is_denied_and_username_scope_stays_narrow(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            # ``role=admin`` without an ADMIN_IDS entry is not the Owner.
            gate_parent = await self._auth(
                session,
                db_user=fx.stray,
                action="read",
                uid=101,
                fake_pg=fake_pg,
            )
            self.assertFalse(gate_parent.allowed)

            staff_a1 = {"pg_admin_username": "pg_a1", "pg_is_owner": False}
            self.assertFalse(pg_user_in_staff_scope(fx.users[101], staff_a1))
            self.assertFalse(pg_user_in_staff_scope(fx.users[202], staff_a1))
            self.assertFalse(pg_user_in_staff_scope(fx.users[102], staff_a1))
            self.assertTrue(pg_user_in_staff_scope(fx.users[201], staff_a1))

    async def test_shop_owner_has_no_panel_user_capability(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            for action in ("read", "disable"):
                gate = await self._auth(
                    session,
                    db_user=fx.ua,
                    action=action,
                    uid=101,
                    fake_pg=fake_pg,
                )
                self.assertFalse(gate.allowed)
                self.assertEqual(gate.reason, "not_owner")
                self.assertIsNone(gate.pg_client)
            fake_pg.get_user_by_id.assert_not_called()
            fake_pg.set_disabled_by_id.assert_not_called()

    async def test_role_admin_without_owner_mapping_denies(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            gate = await self._auth(
                session,
                db_user=fx.stray,
                action="read",
                uid=1,
                fake_pg=fake_pg,
            )
            self.assertFalse(gate.allowed)
            self.assertIn(gate.reason, {"not_owner", "unauthenticated"})

    async def test_shop_bot_isolated(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            gate = await self._auth(
                session,
                db_user=fx.ua,
                action="read",
                uid=101,
                fake_pg=fake_pg,
                is_reseller_bot=True,
            )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "shop_bot_isolated")

    async def test_callback_resource_id_tamper_deny(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            await self._shop_holds(session, shop_user=fx.ub, pg_user_id=102)
            fake_pg = _fake_pg(fx.users)
            gate = await self._auth(
                session,
                db_user=fx.owner_user,
                action="disable",
                uid=102,
                fake_pg=fake_pg,
                callback_data="adm:pg:dis:102",
            )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "resource_out_of_scope")
            fake_pg.set_disabled_by_id.assert_not_called()

    async def test_callback_principal_injection_deny(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            gate = await self._auth(
                session,
                db_user=fx.ua,
                action="read",
                uid=101,
                fake_pg=fake_pg,
                callback_data="adm:pg:u:101:org_principal_id=1",
            )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "identity_tamper")

    async def test_callback_depth_and_pg_username_injection_deny(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            depth = await self._auth(
                session,
                db_user=fx.ua,
                action="disable",
                uid=101,
                fake_pg=fake_pg,
                callback_data="adm:pg:dis:101:org_depth=0",
            )
            uname = await self._auth(
                session,
                db_user=fx.ua,
                action="read",
                uid=101,
                fake_pg=fake_pg,
                callback_data="adm:pg:u:101:pg_username=env_owner",
            )
            self.assertFalse(depth.allowed)
            self.assertEqual(depth.reason, "identity_tamper")
            self.assertFalse(uname.allowed)
            self.assertEqual(uname.reason, "identity_tamper")

    async def test_pg_outage_fail_closed(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = AsyncMock()
            fake_pg.get_user_by_id = AsyncMock(side_effect=RuntimeError("down"))
            gate = await self._auth(
                session,
                db_user=fx.owner_user,
                action="read",
                uid=101,
                fake_pg=fake_pg,
            )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "pg_outage")

    async def test_limited_main_admin_cannot_disable_without_update_right(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            read = await self._auth(
                session,
                db_user=fx.owner_user,
                action="read",
                uid=1,
                fake_pg=fake_pg,
                permissions=USERS_VIEW_ONLY,
            )
            disable = await self._auth(
                session,
                db_user=fx.owner_user,
                action="disable",
                uid=1,
                fake_pg=fake_pg,
                permissions=USERS_VIEW_ONLY,
            )
            self.assertTrue(read.allowed, read.reason)
            self.assertFalse(disable.allowed)
            self.assertEqual(disable.reason, "pg_permission_denied")
            fake_pg.set_disabled_by_id.assert_not_called()

    async def test_shop_owner_never_gets_the_owner_pg_client(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = _fake_pg(fx.users)
            gate = await self._auth(
                session,
                db_user=fx.ua,
                action="disable",
                uid=101,
                fake_pg=fake_pg,
            )
            self.assertFalse(gate.allowed)
            self.assertIsNone(gate.pg_client)
            self.assertIsNone(gate.staff)

    async def test_handler_disable_allow_and_deny(self) -> None:
        import app.bot.handlers.admin_pg_users as mod

        async with self.Session() as session:
            fx = await self._fixtures(session)
            await self._shop_holds(session, shop_user=fx.ub, pg_user_id=102)
            fake_pg = _fake_pg(fx.users)
            cb = SimpleNamespace(
                data="adm:pg:dis:101",
                answer=AsyncMock(),
                message=None,
            )
            patches = self._owner_patches(fake_pg)
            with self._enter(patches):
                await mod.pg_dis(cb, db_user=fx.owner_user, session=session, state=ReasonedState(cb.data))
            fake_pg.set_disabled_by_id.assert_awaited_once_with(101, True)

            cb_b = SimpleNamespace(
                data="adm:pg:dis:102",
                answer=AsyncMock(),
                message=None,
            )
            fake_pg.set_disabled_by_id.reset_mock()
            with self._enter(patches):
                await mod.pg_dis(cb_b, db_user=fx.owner_user, session=session, state=ReasonedState(cb_b.data))
            fake_pg.set_disabled_by_id.assert_not_called()

    async def test_handler_detail_read(self) -> None:
        import app.bot.handlers.admin_pg_users as mod

        async with self.Session() as session:
            fx = await self._fixtures(session)
            await self._shop_holds(session, shop_user=fx.ub, pg_user_id=102)
            fake_pg = _fake_pg(fx.users)
            patches = self._owner_patches(fake_pg)
            cb = SimpleNamespace(
                data="adm:pg:u:101",
                answer=AsyncMock(),
                message=MagicMock(),
            )
            with self._enter(patches), patch.object(
                mod, "_show_user_card", new=AsyncMock()
            ) as show:
                await mod.pg_user_detail(cb, db_user=fx.owner_user, session=session)
            show.assert_awaited_once()
            fake_pg.set_disabled_by_id.assert_not_called()

            cb_b = SimpleNamespace(
                data="adm:pg:u:102",
                answer=AsyncMock(),
                message=MagicMock(),
            )
            with self._enter(patches), patch.object(
                mod, "_show_user_card", new=AsyncMock()
            ) as show_b:
                await mod.pg_user_detail(cb_b, db_user=fx.owner_user, session=session)
            show_b.assert_not_awaited()

if __name__ == "__main__":
    unittest.main()
