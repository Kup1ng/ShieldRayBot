"""Phase 4E — Bot PG template/group authorization: Owner gate on the main bot."""

from __future__ import annotations

import unittest
from contextlib import ExitStack
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import Base
import app.db.models  # noqa: F401
from app.db.models import BotUser, ResellerProfile, Role, UserService
from app.services.bot_pg_catalog_pilot import (
    authorize_bot_pg_catalog_op,
    list_scoped_pg_catalog,
    sanitize_pg_catalog_write_payload,
)
from app.services.bot_pg_object_pilot import authorize_bot_pg_object_op
from app.services.bot_pg_user_pilot import authorize_bot_pg_user_op
from app.services.pg_access import map_pg_role_to_features
from app.services.platform_identity import is_explicit_owner_staff
from tests.pgtest import pg_engine


def _item(oid: int, name: str) -> dict:
    return {"id": oid, "name": name}


VIEW_ONLY = {
    "templates": {
        "read": True,
        "read_simple": True,
        "create": False,
        "update": False,
        "delete": False,
    },
    "groups": {
        "read": True,
        "read_simple": True,
        "create": False,
        "update": False,
        "delete": False,
    },
    "users": {"read": True, "read_simple": True, "create": False, "update": False, "delete": False},
    "nodes": {
        "read": True,
        "read_simple": True,
        "create": False,
        "update": False,
        "delete": False,
        "reconnect": False,
    },
}

def _role(permissions: dict) -> dict:
    return {"id": 10, "name": "ignored", "is_owner": False, "permissions": permissions}


def _fake_pg(*, templates: dict[int, dict], groups: dict[int, dict], users: dict[int, dict] | None = None, nodes: dict[int, dict] | None = None):
    pg = AsyncMock()
    users = users or {}
    nodes = nodes or {}

    async def _get_tpl(tid):
        row = templates.get(int(tid))
        if row is None:
            raise RuntimeError("pg template missing")
        return dict(row)

    async def _list_tpl():
        return [dict(v) for v in templates.values()]

    async def _get_grp(gid):
        row = groups.get(int(gid))
        if row is None:
            raise RuntimeError("pg group missing")
        return dict(row)

    async def _list_grp():
        return [dict(v) for v in groups.values()]

    async def _get_user(uid):
        row = users.get(int(uid))
        if row is None:
            raise RuntimeError("pg user missing")
        return dict(row)

    async def _get_node(nid):
        row = nodes.get(int(nid))
        if row is None:
            raise RuntimeError("pg node missing")
        return dict(row)

    async def _list_nodes():
        return [dict(v) for v in nodes.values()]

    pg.get_user_template = AsyncMock(side_effect=_get_tpl)
    pg.get_user_templates = AsyncMock(side_effect=_list_tpl)
    pg.get_user_templates_simple = AsyncMock(side_effect=_list_tpl)
    pg.create_user_template = AsyncMock(return_value={"id": 501})
    pg.modify_user_template = AsyncMock(side_effect=lambda tid, _p: dict(templates[int(tid)]))
    pg.delete_user_template = AsyncMock(return_value=None)
    pg.get_group = AsyncMock(side_effect=_get_grp)
    pg.get_groups = AsyncMock(side_effect=_list_grp)
    pg.get_groups_simple = AsyncMock(side_effect=_list_grp)
    pg.create_group = AsyncMock(return_value={"id": 601})
    pg.modify_group = AsyncMock(side_effect=lambda gid, _p: dict(groups[int(gid)]))
    pg.delete_group = AsyncMock(return_value=None)
    pg.get_user_by_id = AsyncMock(side_effect=_get_user)
    pg.get_node = AsyncMock(side_effect=_get_node)
    pg.get_nodes = AsyncMock(side_effect=_list_nodes)
    return pg


class Phase4EBotPgCatalogTests(unittest.IsolatedAsyncioTestCase):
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
            telegram_id=66001, role=Role.USER.value, referral_code="own4e"
        )
        session.add(owner_user)
        ua, _pa = await self._shop(session, tid=66010, code="a4e", uname="shopa")
        _ub, _pb = await self._shop(session, tid=66020, code="b4e", uname="shopb")
        stray = BotUser(
            telegram_id=66099, role=Role.ADMIN.value, referral_code="adm4e"
        )
        session.add(stray)
        await session.flush()
        held_customer = BotUser(
            telegram_id=66101,
            role=Role.USER.value,
            referral_code="c4e101",
            reseller_id=ua.id,
        )
        session.add(held_customer)
        await session.flush()
        session.add(
            UserService(
                bot_user_id=held_customer.id,
                pg_user_id=101,
                pg_username="vpn_101",
                shop_id=ua.id,
            )
        )
        await session.commit()
        templates = {
            10: _item(10, "tpl_a"),
            20: _item(20, "tpl_b"),
            99: _item(99, "tpl_unknown"),
        }
        groups = {
            1: _item(1, "grp_a"),
            2: _item(2, "grp_b"),
            9: _item(9, "grp_unknown"),
        }
        users = {
            101: {"id": 101, "username": "vpn_101", "admin": {"username": "env_owner"}},
            102: {"id": 102, "username": "vpn_102", "admin": {"username": "env_owner"}},
        }
        nodes = {11: {"id": 11, "name": "n11", "admin": {"username": "env_owner"}}}
        return SimpleNamespace(
            owner_user=owner_user,
            ua=ua,
            stray=stray,
            templates=templates,
            groups=groups,
            users=users,
            nodes=nodes,
        )

    def _owner_caps(self, permissions: dict | None = None):
        """The main admin's live capabilities: a full PasarGuard owner, or a limited role."""
        if permissions is None:
            return {
                "ok": True,
                "features": ["pg_templates", "pg_groups", "pg_users", "pg_nodes"],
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
                "app.services.bot_pg_catalog_authz.bot_pg_client_for_identity",
                return_value=(fake_pg, False),
            ),
            patch(
                "app.services.pg_quota.assert_can_mutate_owned_users",
                new=AsyncMock(return_value=None),
            ),
            patch(
                "app.config.get_settings",
                return_value=SimpleNamespace(admin_ids={66001}),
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

    def _pg(self, fx):
        return _fake_pg(
            templates=fx.templates,
            groups=fx.groups,
            users=fx.users,
            nodes=fx.nodes,
        )

    async def _auth(
        self,
        session,
        *,
        db_user,
        kind,
        action,
        fake_pg,
        permissions=None,
        **kwargs,
    ):
        patches = self._patches(fake_pg, permissions)
        with self._enter(patches):
            return await authorize_bot_pg_catalog_op(
                session,
                db_user=db_user,
                kind=kind,
                action=action,
                **kwargs,
            )

    def test_sanitize_strips_owner_fields(self) -> None:
        cleaned = sanitize_pg_catalog_write_payload(
            {"name": "t", "admin": "env_owner", "web_owner": True}
        )
        self.assertEqual(cleaned.get("name"), "t")
        self.assertNotIn("admin", cleaned)
        self.assertNotIn("org_principal_id", cleaned)
        self.assertNotIn("web_owner", cleaned)

    async def test_a_owner_template_list_read(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = self._pg(fx)
            listed = await self._auth(
                session,
                db_user=fx.owner_user,
                kind="templates",
                action="list",
                fake_pg=fake_pg,
                callback_data="adm:pg:template",
            )
            self.assertTrue(listed.allowed, listed.reason)
            self.assertEqual(listed.resolution.channel, "owner")
            rows = await list_scoped_pg_catalog(listed, kind="templates")
            ids = {int(t["id"]) for t in rows}
            self.assertIn(10, ids)
            self.assertIn(20, ids)
            self.assertIn(99, ids)
            read = await self._auth(
                session,
                db_user=fx.owner_user,
                kind="templates",
                action="read",
                fake_pg=fake_pg,
                object_id=99,
            )
            self.assertTrue(read.allowed, read.reason)
            self.assertTrue(is_explicit_owner_staff(read.staff))

    async def test_b_owner_template_mutation(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = self._pg(fx)
            upd = await self._auth(
                session,
                db_user=fx.owner_user,
                kind="templates",
                action="update",
                fake_pg=fake_pg,
                object_id=10,
                group_ids=[1],
            )
            created = await self._auth(
                session,
                db_user=fx.owner_user,
                kind="templates",
                action="create",
                fake_pg=fake_pg,
                group_ids=[1, 2],
            )
            deleted = await self._auth(
                session,
                db_user=fx.owner_user,
                kind="templates",
                action="delete",
                fake_pg=fake_pg,
                object_id=20,
            )
            self.assertTrue(upd.allowed, upd.reason)
            self.assertTrue(created.allowed, created.reason)
            self.assertTrue(deleted.allowed, deleted.reason)

    async def test_c_shop_owner_gets_no_template_or_group_access(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = self._pg(fx)
            cases = [
                ("templates", "list", {"callback_data": "adm:pg:template"}),
                ("templates", "read", {"object_id": 10}),
                ("templates", "read", {"object_id": 20}),
                ("templates", "update", {"object_id": 10}),
                ("templates", "create", {"group_ids": [1]}),
                ("groups", "list", {"callback_data": "adm:pg:group"}),
                ("groups", "read", {"object_id": 1}),
                ("groups", "delete", {"object_id": 2}),
            ]
            for kind, action, extra in cases:
                gate = await self._auth(
                    session,
                    db_user=fx.ua,
                    kind=kind,
                    action=action,
                    fake_pg=fake_pg,
                    **extra,
                )
                self.assertFalse(gate.allowed, (kind, action, extra))
                self.assertEqual(gate.reason, "not_owner", (kind, action, extra))
                self.assertIsNone(gate.pg_client)
                self.assertIsNone(gate.staff)
            fake_pg.get_user_templates.assert_not_called()
            fake_pg.get_groups.assert_not_called()
            fake_pg.modify_user_template.assert_not_called()
            fake_pg.create_user_template.assert_not_called()
            fake_pg.delete_group.assert_not_called()

    async def test_j_owner_group_mutation(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = self._pg(fx)
            upd = await self._auth(
                session,
                db_user=fx.owner_user,
                kind="groups",
                action="update",
                fake_pg=fake_pg,
                object_id=2,
            )
            created = await self._auth(
                session,
                db_user=fx.owner_user,
                kind="groups",
                action="create",
                fake_pg=fake_pg,
            )
            self.assertTrue(upd.allowed, upd.reason)
            self.assertTrue(created.allowed, created.reason)

    async def test_k_id_tampering_deny(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = self._pg(fx)
            cases = [
                ("read", "adm:pg:settpl:20"),
                ("read", "adm:pg:settpl:999"),
                ("list", "adm:pg:template:10"),
                ("update", "adm:pg:toggrp:2"),
            ]
            for action, data in cases:
                kind = "groups" if "grp" in data else "templates"
                gate = await self._auth(
                    session,
                    db_user=fx.ua,
                    kind=kind,  # type: ignore[arg-type]
                    action=action,  # type: ignore[arg-type]
                    fake_pg=fake_pg,
                    callback_data=data,
                )
                self.assertFalse(gate.allowed, data)
            # Even the owner is refused a callback that names no real template or carries extra fields.
            for action, data in [("read", "adm:pg:settpl:999"), ("list", "adm:pg:template:10")]:
                gate = await self._auth(
                    session,
                    db_user=fx.owner_user,
                    kind="templates",
                    action=action,  # type: ignore[arg-type]
                    fake_pg=fake_pg,
                    callback_data=data,
                )
                self.assertFalse(gate.allowed, data)

    async def test_l_identity_injection_deny(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = self._pg(fx)
            cases = [
                ("list", "adm:pg:template:org_principal_id=1"),
                ("list", "adm:pg:group:parent_id=1"),
                ("read", "adm:pg:settpl:10:org_depth=0"),
                ("update", "adm:pg:toggrp:1:web_owner=1"),
                ("create", "adm:pg:template:pg_username=env_owner"),
                ("list", "adm:pg:template:principal_id=1"),
                ("list", "adm:pg:group:depth=0"),
            ]
            for action, data in cases:
                kind = "groups" if "group" in data or "grp" in data else "templates"
                gate = await self._auth(
                    session,
                    db_user=fx.ua,
                    kind=kind,  # type: ignore[arg-type]
                    action=action,  # type: ignore[arg-type]
                    fake_pg=fake_pg,
                    callback_data=data,
                )
                self.assertFalse(gate.allowed, data)
                self.assertEqual(gate.reason, "identity_tamper", data)

    async def test_m_pg_outage_deny(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = AsyncMock()
            fake_pg.get_user_template = AsyncMock(side_effect=RuntimeError("down"))
            fake_pg.get_group = AsyncMock(side_effect=RuntimeError("down"))
            tpl = await self._auth(
                session,
                db_user=fx.owner_user,
                kind="templates",
                action="read",
                fake_pg=fake_pg,
                object_id=10,
            )
            grp = await self._auth(
                session,
                db_user=fx.owner_user,
                kind="groups",
                action="read",
                fake_pg=fake_pg,
                object_id=1,
            )
            self.assertFalse(tpl.allowed)
            self.assertEqual(tpl.reason, "pg_outage")
            self.assertFalse(grp.allowed)
            self.assertEqual(grp.reason, "pg_outage")

    async def test_n_limited_main_admin_follows_its_own_panel_rights(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = self._pg(fx)
            view_only = await self._auth(
                session,
                db_user=fx.owner_user,
                kind="templates",
                action="list",
                fake_pg=fake_pg,
                permissions=VIEW_ONLY,
                callback_data="adm:pg:template",
            )
            update = await self._auth(
                session,
                db_user=fx.owner_user,
                kind="templates",
                action="update",
                fake_pg=fake_pg,
                permissions=VIEW_ONLY,
                object_id=10,
            )
            self.assertTrue(view_only.allowed, view_only.reason)
            self.assertFalse(update.allowed)
            self.assertEqual(update.reason, "pg_permission_denied")
            fake_pg.modify_user_template.assert_not_called()

    async def test_o_admin_role_without_admin_ids_entry_deny(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = self._pg(fx)
            gate = await self._auth(
                session,
                db_user=fx.stray,
                kind="templates",
                action="list",
                fake_pg=fake_pg,
                callback_data="adm:pg:template",
            )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "not_owner")

    async def test_p_shop_bot_deny(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = self._pg(fx)
            gate = await self._auth(
                session,
                db_user=fx.ua,
                kind="templates",
                action="list",
                fake_pg=fake_pg,
                callback_data="adm:pg:template",
                is_reseller_bot=True,
            )
            self.assertFalse(gate.allowed)
            self.assertEqual(gate.reason, "shop_bot_isolated")
            grp = await self._auth(
                session,
                db_user=fx.ua,
                kind="groups",
                action="list",
                fake_pg=fake_pg,
                callback_data="adm:pg:group",
                is_reseller_bot=True,
            )
            self.assertFalse(grp.allowed)
            self.assertEqual(grp.reason, "shop_bot_isolated")

    async def test_q_shop_owner_never_receives_owner_pg_client(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            owner_pg = MagicMock()
            with patch(
                "app.config.get_settings",
                return_value=SimpleNamespace(admin_ids={66001}),
            ), patch(
                "app.services.pg_access.resolve_platform_pg_capabilities",
                new=AsyncMock(return_value=self._owner_caps()),
            ), patch(
                "app.services.pasarguard.get_pg",
                return_value=owner_pg,
            ) as gp:
                gate = await authorize_bot_pg_catalog_op(
                    session,
                    db_user=fx.ua,
                    kind="templates",
                    action="list",
                    callback_data="adm:pg:template",
                )
            self.assertFalse(gate.allowed)
            self.assertIsNone(gate.pg_client)
            self.assertFalse(gate.as_owner_client)
            self.assertIsNone(gate.staff)
            gp.assert_not_called()

    async def test_r_phase4b_4c_4d_unchanged(self) -> None:
        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = self._pg(fx)
            common = self._patches(fake_pg) + (
                patch(
                    "app.services.bot_pg_user_authz.bot_pg_client_for_identity",
                    return_value=(fake_pg, False),
                ),
                patch(
                    "app.services.bot_pg_object_authz.bot_pg_client_for_identity",
                    return_value=(fake_pg, False),
                ),
            )
            with self._enter(common):
                user = await authorize_bot_pg_user_op(
                    session,
                    db_user=fx.owner_user,
                    action="read",
                    callback_data="adm:pg:u:102",
                )
                held = await authorize_bot_pg_user_op(
                    session,
                    db_user=fx.owner_user,
                    action="read",
                    callback_data="adm:pg:u:101",
                )
            self.assertTrue(user.allowed, user.reason)
            # Panel user 101 is held by shop A's service row: hidden from the owner.
            self.assertFalse(held.allowed)
            self.assertEqual(held.reason, "resource_out_of_scope")
            with self._enter(common):
                node = await authorize_bot_pg_object_op(
                    session,
                    db_user=fx.owner_user,
                    kind="nodes",
                    action="read",
                    callback_data="adm:pg:n:11",
                )
            self.assertTrue(node.allowed, node.reason)

    async def test_handler_template_group_hints(self) -> None:
        import app.bot.handlers.admin as mod

        async with self.Session() as session:
            fx = await self._fixtures(session)
            fake_pg = self._pg(fx)
            patches = self._patches(fake_pg)
            cb = SimpleNamespace(
                data="adm:pg:template",
                answer=AsyncMock(),
                message=SimpleNamespace(edit_text=AsyncMock()),
            )
            with self._enter(patches):
                await mod.adm_pg_template_hint(cb, fx.owner_user, session=session)
            cb.message.edit_text.assert_awaited()
            text = cb.message.edit_text.await_args.args[0]
            self.assertIn("tpl_a", text)
            self.assertIn("tpl_b", text)

            cb_g = SimpleNamespace(
                data="adm:pg:group",
                answer=AsyncMock(),
                message=SimpleNamespace(edit_text=AsyncMock()),
            )
            with self._enter(patches):
                await mod.adm_pg_group_hint(cb_g, fx.owner_user, session=session)
            shown = cb_g.message.edit_text.await_args.args[0]
            self.assertIn("grp_a", shown)
            self.assertIn("grp_b", shown)

            # A shop owner gets an alert and no catalog text.
            cb_shop = SimpleNamespace(
                data="adm:pg:template",
                answer=AsyncMock(),
                message=SimpleNamespace(edit_text=AsyncMock()),
            )
            with self._enter(patches):
                await mod.adm_pg_template_hint(cb_shop, fx.ua, session=session)
            cb_shop.message.edit_text.assert_not_awaited()
            self.assertTrue(cb_shop.answer.await_args.kwargs.get("show_alert"))

if __name__ == "__main__":
    unittest.main()
