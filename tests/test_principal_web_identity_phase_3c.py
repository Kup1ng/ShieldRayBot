"""Phase 3C — Level-2 Principal Web identity tests.

Reuses Phase 2B login / session / resolve. No second auth system.
Never assert or print actual credential values beyond inequality checks.
"""

from __future__ import annotations

import logging
import unittest
from types import SimpleNamespace

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import Base
import app.db.models  # noqa: F401
from app.services.authz import (
    authz_from_staff,
    authorize,
)
from app.services.org_principals import (
    create_principal,
    ensure_owner_principal,
)
from app.services.pasarguard import PasarGuardError, get_pg_for_principal
from app.services.resource_principal import (
    resolve_resource_principal,
    resource_in_principal_scope,
)
from app.services.secret_box import encrypt_secret
from tests.pgtest import pg_engine
from tests.principal_identity_rows import legacy_web_identity


_WEB_A1 = "WebA1login12!@"
_WEB_A2 = "WebA2login12!@"
_PG_A = "ParentA12!@xx"
_PG_A1 = "ChildA112!@yy"
_PG_A2 = "ChildA234!@zz"
_PG_B = "ParentB56!@aa"
_PG_B1 = "ChildB178!@bb"
_OWNER_PG = "env_owner_pg"


class CapturingHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.messages.append(self.format(record))
        except Exception:
            self.messages.append(record.getMessage())


class Phase3CLevel2WebIdentityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(
            self.engine, expire_on_commit=False, class_=AsyncSession
        )

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def _tree(self, session: AsyncSession):
        owner = await ensure_owner_principal(session)
        a = await create_principal(
            session,
            parent_id=int(owner.id),
            depth=1,
            pg_username="l1_a",
            pg_password_enc=encrypt_secret(_PG_A),
        )
        a1 = await create_principal(
            session,
            parent_id=int(a.id),
            depth=2,
            pg_username="l2_a1",
            pg_password_enc=encrypt_secret(_PG_A1),
        )
        a2 = await create_principal(
            session,
            parent_id=int(a.id),
            depth=2,
            pg_username="l2_a2",
            pg_password_enc=encrypt_secret(_PG_A2),
        )
        b = await create_principal(
            session,
            parent_id=int(owner.id),
            depth=1,
            pg_username="l1_b",
            pg_password_enc=encrypt_secret(_PG_B),
        )
        b1 = await create_principal(
            session,
            parent_id=int(b.id),
            depth=2,
            pg_username="l2_b1",
            pg_password_enc=encrypt_secret(_PG_B1),
        )
        await legacy_web_identity(
            session, principal_id=int(a.id), web_username="l1_a", password=_WEB_A1
        )
        await legacy_web_identity(
            session, principal_id=int(a1.id), web_username="l2_a1", password=_WEB_A1
        )
        await legacy_web_identity(
            session, principal_id=int(a2.id), web_username="l2_a2", password=_WEB_A2
        )
        await session.commit()
        return owner, a, a1, a2, b, b1


    def _resource_ok(self, staff: dict, resource_pid: int) -> bool:
        res = resolve_resource_principal(
            SimpleNamespace(owner_principal_id=int(resource_pid))
        )
        vis = frozenset(int(x) for x in staff.get("org_visible_principal_ids") or [])
        scoped = resource_in_principal_scope(
            actor_visible_principal_ids=vis, resolution=res
        )
        decision = authorize(
            authenticated=True,
            ctx=authz_from_staff(staff),
            resource_principal_id=int(resource_pid),
            pg_permission_ok=True,
            local_safety_ok=True,
        )
        return scoped and decision.allowed


    async def test_disabled_parent_blocks_pg_client(self) -> None:
        async with self.Session() as session:
            _o, a, a1, _a2, _b, _b1 = await self._tree(session)
            a.status = "disabled"
            await session.commit()
            with self.assertRaises(PasarGuardError):
                await get_pg_for_principal(session, principal_id=int(a1.id))


if __name__ == "__main__":
    unittest.main()
