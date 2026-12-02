"""Approving an application is claimed once: a second approve never creates a second shop profile."""

from __future__ import annotations

import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Base, BotUser, ResellerApplication, ResellerApplicationStatus, ResellerProfile, Role
from app.services.resellers import (
    ALREADY_RESELLER,
    APP_ALREADY_DONE,
    APP_NOT_APPROVABLE,
    approve_application,
    create_application,
    provision_reseller,
    reject_application,
)
from tests.pgtest import pg_engine

APPLICANT = 9
OTHER = 10


class ApproveIdempotentTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.Session() as session:
            session.add_all([
                BotUser(id=APPLICANT, telegram_id=99, referral_code="u9", role="user"),
                BotUser(id=OTHER, telegram_id=100, referral_code="u10", role="user"),
            ])
            await session.flush()
            session.add(ResellerApplication(
                id=1, user_id=APPLICANT, note="فروشگاه کوچک", status=ResellerApplicationStatus.AWAITING_APPROVAL.value,
            ))
            await session.commit()
        self.panel = MagicMock()
        self.patches = [
            patch("app.services.pasarguard.get_pg", return_value=self.panel),
            patch("app.services.resellers.get_reseller_panel_base_url", AsyncMock(return_value="https://panel.example")),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def _approve(self, app_id: int = 1) -> dict:
        async with self.Session() as session:
            app = await session.get(ResellerApplication, app_id)
            return await approve_application(session, app, reviewer_tg=1, panel_base_url="https://panel.example")

    async def _profiles(self, user_id: int = APPLICANT) -> int:
        async with self.Session() as session:
            return int(await session.scalar(
                select(func.count()).select_from(ResellerProfile).where(ResellerProfile.user_id == user_id)
            ))

    async def test_approve_creates_one_profile_and_web_login_without_touching_the_panel(self) -> None:
        creds = await self._approve()
        self.assertTrue(creds["web_username"])
        self.assertTrue(creds["web_password"])
        self.assertEqual(await self._profiles(), 1)
        self.assertEqual(self.panel.method_calls, [])
        async with self.Session() as session:
            app = await session.get(ResellerApplication, 1)
            user = await session.get(BotUser, APPLICANT)
        self.assertEqual(app.status, ResellerApplicationStatus.APPROVED.value)
        self.assertEqual(user.role, Role.RESELLER.value)

    async def test_repeated_approval_does_not_create_a_second_profile(self) -> None:
        await self._approve()
        with self.assertRaisesRegex(ValueError, APP_ALREADY_DONE):
            await self._approve()
        self.assertEqual(await self._profiles(), 1)

    async def test_concurrent_approvals_create_one_profile(self) -> None:
        results = await asyncio.gather(self._approve(), self._approve(), return_exceptions=True)
        self.assertEqual(sum(1 for r in results if isinstance(r, dict)), 1)
        self.assertTrue(all(isinstance(r, ValueError) for r in results if not isinstance(r, dict)))
        self.assertEqual(await self._profiles(), 1)

    async def test_a_rejected_application_cannot_be_approved_and_a_decided_one_cannot_be_rejected(self) -> None:
        async with self.Session() as session:
            await reject_application(session, await session.get(ResellerApplication, 1), reviewer_tg=1)
        with self.assertRaisesRegex(ValueError, APP_NOT_APPROVABLE):
            await self._approve()
        self.assertEqual(await self._profiles(), 0)
        async with self.Session() as session:
            with self.assertRaises(ValueError):
                await reject_application(session, await session.get(ResellerApplication, 1), reviewer_tg=1)

    async def test_a_failed_provision_leaves_the_application_open_for_another_try(self) -> None:
        with patch("app.services.resellers.make_reseller", AsyncMock(side_effect=RuntimeError("db down"))):
            with self.assertRaises(RuntimeError):
                await self._approve()
        async with self.Session() as session:
            self.assertEqual(
                (await session.get(ResellerApplication, 1)).status, ResellerApplicationStatus.AWAITING_APPROVAL.value
            )
        await self._approve()
        self.assertEqual(await self._profiles(), 1)

    async def test_an_existing_reseller_keeps_its_profile_when_approved(self) -> None:
        async with self.Session() as session:
            await provision_reseller(session, user=await session.get(BotUser, APPLICANT))
        creds = await self._approve()
        self.assertTrue(creds.get("already_provisioned"))
        self.assertIsNone(creds["web_password"])
        self.assertEqual(await self._profiles(), 1)

    async def test_manual_grant_refuses_a_second_profile(self) -> None:
        async with self.Session() as session:
            await provision_reseller(session, user=await session.get(BotUser, OTHER))
        async with self.Session() as session:
            with self.assertRaisesRegex(ValueError, ALREADY_RESELLER):
                await provision_reseller(session, user=await session.get(BotUser, OTHER))
        self.assertEqual(await self._profiles(OTHER), 1)

    async def test_one_open_application_per_user_and_the_note_is_kept_short(self) -> None:
        async with self.Session() as session:
            user = await session.get(BotUser, APPLICANT)
            with self.assertRaises(ValueError):
                await create_application(session, user=user, note="again")
            other = await session.get(BotUser, OTHER)
            app = await create_application(session, user=other, note="x" * 900)
        self.assertEqual(len(app.note), 500)
        self.assertEqual(app.status, ResellerApplicationStatus.AWAITING_APPROVAL.value)


if __name__ == "__main__":
    unittest.main()
