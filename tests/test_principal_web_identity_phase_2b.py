"""Phase 2B — Level-1 OrgPrincipal Web identity / login tests."""

from __future__ import annotations

import unittest

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import Base
import app.db.models  # noqa: F401
from app.db.models import OrgPrincipal
from app.services.authz import (
    authz_from_staff,
    has_org_global_scope,
    is_explicit_org_owner,
)
from app.services.org_principals import (
    attach_org_principal_fields,
    create_principal,
    ensure_owner_principal,
)
from app.services.org_scope import visible_principal_ids
from app.services.platform_identity import is_explicit_owner_staff
from tests.pgtest import pg_engine


_WEB_PASSWORD = "WebLogin12!@Ab"


class Phase2BWebIdentityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(
            self.engine, expire_on_commit=False, class_=AsyncSession
        )

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def _level1(
        self, session: AsyncSession, *, pg_username: str
    ) -> OrgPrincipal:
        owner = await ensure_owner_principal(session)
        p = await create_principal(
            session,
            parent_id=int(owner.id),
            depth=1,
            pg_username=pg_username,
        )
        await session.flush()
        return p


    async def test_i_role_admin_alone_not_owner(self) -> None:
        staff = {"role": "admin", "username": "legacy"}
        self.assertFalse(is_explicit_owner_staff(staff))
        self.assertFalse(is_explicit_org_owner(authz_from_staff(staff)))
        self.assertFalse(has_org_global_scope(authz_from_staff(staff)))


    async def test_l_owner_login_path_unchanged(self) -> None:
        async with self.Session() as session:
            owner = await ensure_owner_principal(session)
            await session.commit()
            staff = attach_org_principal_fields(
                {"role": "admin", "web_owner": True, "username": "owner"},
                owner,
                visible_principal_ids=await visible_principal_ids(session, owner),
            )
            self.assertTrue(is_explicit_owner_staff(staff))
            self.assertTrue(is_explicit_org_owner(authz_from_staff(staff)))
            self.assertTrue(has_org_global_scope(authz_from_staff(staff)))
            # Owner session still uses role=admin + web_owner, not role=principal
            self.assertEqual(staff.get("role"), "admin")
            self.assertTrue(staff.get("web_owner"))


if __name__ == "__main__":
    unittest.main()
