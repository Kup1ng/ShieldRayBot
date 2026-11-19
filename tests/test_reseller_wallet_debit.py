"""Manual reseller wallet changes: never below zero, once per form, recorded on the wallet ledger."""

from __future__ import annotations

import unittest
from unittest import mock
from urllib.parse import parse_qs, urlparse


import httpx
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.reseller_pages import register_reseller_pages
from app.db import Base
from app.db.models import BotUser, ResellerProfile, WalletTransaction
from app.services import reseller_wallet
from app.services.reseller_wallet import WalletChange, adjust_reseller_wallet, change_notice
from tests.pgtest import pg_engine

SHOP = 5
OTHER_SHOP = 7


class _Db:
    async def setup(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.Session() as session:
            session.add_all([
                BotUser(id=SHOP, telegram_id=105, referral_code="p", role="reseller", wallet_balance=50_000),
                BotUser(id=OTHER_SHOP, telegram_id=107, referral_code="q", role="reseller", wallet_balance=50_000),
            ])
            await session.flush()
            session.add_all([ResellerProfile(user_id=SHOP), ResellerProfile(user_id=OTHER_SHOP)])
            await session.commit()

    async def balance(self, user_id: int) -> int:
        async with self.Session() as session:
            return int((await session.get(BotUser, user_id)).wallet_balance)

    async def wallet_ledger(self) -> list[WalletTransaction]:
        async with self.Session() as session:
            return list((await session.execute(select(WalletTransaction).order_by(WalletTransaction.id))).scalars())


class WalletFormTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.db = _Db()
        await self.db.setup()

        async def get_db():
            async with self.db.Session() as session:
                yield session

        app = FastAPI()
        register_reseller_pages(app, render=None, require_admin=lambda: {"username": "owner"}, get_db=get_db)
        # On the test's own event loop, where the asyncpg engine lives (TestClient runs another loop).
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)
        self.followups = mock.patch.object(reseller_wallet, "schedule_followups")
        self.scheduled = self.followups.start()
        self.addCleanup(self.followups.stop)

    async def asyncTearDown(self) -> None:
        await self.db.engine.dispose()

    async def submit(self, shop: int = SHOP, **form) -> dict[str, list[str]]:
        response = await self.client.post(f"/resellers/{shop}/billing-topup", data=form, follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        return parse_qs(urlparse(response.headers["location"]).query)

    async def test_the_decrease_button_lowers_the_wallet(self) -> None:
        query = await self.submit(amount="15000", mode="debit", nonce="n" * 16)
        self.assertIn("ok", query)
        self.assertEqual(await self.db.balance(SHOP), 35_000)
        self.assertEqual([tx.amount for tx in await self.db.wallet_ledger()], [-15_000])
        self.scheduled.assert_called_once()

    async def test_a_form_without_a_mode_is_still_a_charge(self) -> None:
        await self.submit(amount="15000", nonce="n" * 16)
        self.assertEqual(await self.db.balance(SHOP), 65_000)

    async def test_a_decrease_too_large_shows_an_error(self) -> None:
        query = await self.submit(amount="90000", mode="debit", nonce="n" * 16)
        self.assertIn("کافی نیست", query["err"][0])
        self.assertEqual(await self.db.balance(SHOP), 50_000)
        self.assertEqual(await self.db.wallet_ledger(), [])

    async def test_the_same_form_submitted_twice_changes_the_wallet_once(self) -> None:
        await self.submit(amount="10000", mode="debit", nonce="n" * 16)
        await self.submit(amount="10000", mode="debit", nonce="n" * 16)
        self.assertEqual(await self.db.balance(SHOP), 40_000)
        self.assertEqual(len(await self.db.wallet_ledger()), 1)

    async def test_a_long_note_is_saved_once_instead_of_failing(self) -> None:
        note = "ی" * 200
        for _ in range(2):
            query = await self.submit(amount="10000", mode="credit", note=note, nonce="n" * 16)
            self.assertIn("ok", query)
        self.assertEqual(await self.db.balance(SHOP), 60_000)
        self.assertEqual(len(await self.db.wallet_ledger()), 1)

    async def test_a_signed_or_tiny_amount_is_refused(self) -> None:
        for amount in ("-5000", "500"):
            self.assertIn("err", await self.submit(amount=amount, mode="debit", nonce="n" * 16))
        self.assertEqual(await self.db.balance(SHOP), 50_000)


class ResellerWalletServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.db = _Db()
        await self.db.setup()

    async def asyncTearDown(self) -> None:
        await self.db.engine.dispose()

    async def adjust(self, shop: int, amount, mode: str, key: str | None = "k") -> WalletChange:
        async with self.db.Session() as session:
            user = await session.get(BotUser, shop)
            return await adjust_reseller_wallet(session, user, amount, mode=mode, actor="owner", idempotency_key=key)

    async def test_a_change_is_recorded_on_the_wallet_ledger(self) -> None:
        change = await self.adjust(SHOP, 20_000, "debit")
        self.assertEqual((change.mode, change.amount, change.balance), ("debit", 20_000, 30_000))
        self.assertEqual([tx.amount for tx in await self.db.wallet_ledger()], [-20_000])

    async def test_a_decrease_above_the_balance_is_refused_and_changes_nothing(self) -> None:
        with self.assertRaises(ValueError):
            await self.adjust(SHOP, 60_000, "debit")
        self.assertEqual(await self.db.balance(SHOP), 50_000)
        self.assertEqual(await self.db.wallet_ledger(), [])

    async def test_non_positive_or_non_integer_amounts_are_refused(self) -> None:
        for amount in (0, -1000, True, 1000.0):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                await self.adjust(SHOP, amount, "debit")
        self.assertEqual(await self.db.balance(SHOP), 50_000)

    async def test_a_replayed_form_is_not_announced_again(self) -> None:
        first = await self.adjust(SHOP, 10_000, "credit", key="same")
        again = await self.adjust(SHOP, 10_000, "credit", key="same")
        self.assertFalse(first.replayed)
        self.assertTrue(again.replayed)
        self.assertEqual(await self.db.balance(SHOP), 60_000)
        with mock.patch.object(reseller_wallet.asyncio, "get_running_loop") as loop:
            reseller_wallet.schedule_followups(again)
        loop.assert_not_called()

    async def test_same_client_key_does_not_collide_across_resellers_or_directions(self) -> None:
        nonce = "client-nonce-0011"
        first = await self.adjust(SHOP, 5_000, "credit", key=nonce)
        other = await self.adjust(OTHER_SHOP, 5_000, "credit", key=nonce)
        debit = await self.adjust(SHOP, 5_000, "debit", key=nonce)
        self.assertFalse(first.replayed)
        self.assertFalse(other.replayed)
        self.assertFalse(debit.replayed)
        self.assertEqual(await self.db.balance(SHOP), 50_000)
        self.assertEqual(await self.db.balance(OTHER_SHOP), 55_000)
        self.assertEqual(len({tx.idempotency_key for tx in await self.db.wallet_ledger()}), 3)

    async def test_followups_tell_the_reseller(self) -> None:
        change = WalletChange(SHOP, "debit", 50_000, 0, None)
        notify = mock.AsyncMock()
        with mock.patch("app.db.session.SessionLocal", self.db.Session), \
                mock.patch.object(reseller_wallet, "_send_reseller_notice", notify):
            await reseller_wallet._run_followups(change)
        notify.assert_awaited_once()
        self.assertEqual(notify.await_args.args[1], SHOP)

    async def test_a_failed_notice_does_not_raise(self) -> None:
        change = WalletChange(SHOP, "credit", 5_000, 55_000, None)
        with mock.patch("app.db.session.SessionLocal", self.db.Session), \
                mock.patch.object(reseller_wallet, "_send_reseller_notice", mock.AsyncMock(side_effect=RuntimeError)):
            await reseller_wallet._run_followups(change)

    def test_the_notice_escapes_the_admin_note(self) -> None:
        text = change_notice(WalletChange(SHOP, "debit", 5_000, 45_000, "<b>x</b>"))
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", text)
        self.assertNotIn("<b>x</b>", text)



class UserPageResellerWalletTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        from app.api.user_pages import register_user_pages

        self.db = _Db()
        await self.db.setup()

        async def get_db():
            async with self.db.Session() as session:
                yield session

        owner = {"role": "admin", "org_principal_id": 1, "org_depth": 0, "org_parent_id": None, "username": "owner"}
        app = FastAPI()
        register_user_pages(app, render=None, require_admin=lambda: owner, get_db=get_db)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)
        patcher = mock.patch.object(reseller_wallet, "schedule_followups")
        self.scheduled = patcher.start()
        self.addCleanup(patcher.stop)

    async def asyncTearDown(self) -> None:
        await self.db.engine.dispose()

    async def test_a_reseller_changed_from_the_user_page_is_told_like_on_the_reseller_page(self) -> None:
        response = await self.client.post(
            f"/users/{SHOP}/wallet-credit",
            data={"amount": "5000", "mode": "debit", "note": "کاهش دستی تست", "nonce": "n" * 16},
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 303)
        self.assertEqual(await self.db.balance(SHOP), 45_000)
        self.assertEqual([tx.amount for tx in await self.db.wallet_ledger()], [-5_000])
        self.scheduled.assert_called_once()


def _render_reseller_page() -> str:
    from types import SimpleNamespace

    from app.api.app import templates

    return templates.env.get_template("_reseller_edit_body.html").render(
        request=SimpleNamespace(url=SimpleNamespace(path="/resellers"), state=SimpleNamespace(), query_params={}),
        user=SimpleNamespace(id=SHOP, wallet_balance=50_000, full_name="r", username="r", telegram_id=1, role="reseller"),
        profile=SimpleNamespace(is_active=True, pg_admin_username="x"),
        topup_nonce="n" * 16, staff={"role": "admin"},
    )


class ResellerPageFormTests(unittest.TestCase):
    def test_a_reseller_gets_one_wallet_form_with_both_buttons(self) -> None:
        html = _render_reseller_page()
        self.assertEqual(html.count('name="mode" value="debit"'), 1)
        self.assertEqual(html.count('name="mode" value="credit"'), 1)
        self.assertIn(f'action="/resellers/{SHOP}/billing-topup"', html)
        self.assertNotIn("همان لحظه قطع", html)


class BotConfirmTextTests(unittest.TestCase):
    def text(self, amount: int, mode: str) -> str:
        from types import SimpleNamespace

        from app.bot.handlers.admin_wallet_adjust import _reseller_wallet_confirm_text

        user = SimpleNamespace(full_name="<i>shop</i>", telegram_id=1, wallet_balance=50_000)
        return _reseller_wallet_confirm_text(user, amount, mode, reason="تعدیل دستی تست")

    def test_emptying_the_wallet_only_shows_the_balance_after(self) -> None:
        text = self.text(50_000, "debit")
        self.assertIn("موجودی بعد از تأیید", text)
        self.assertNotIn("قطع می‌شوند", text)

    def test_a_shortfall_is_shown_before_applying(self) -> None:
        self.assertIn("موجودی کافی نیست", self.text(60_000, "debit"))

    def test_the_reseller_name_is_escaped(self) -> None:
        self.assertIn("&lt;i&gt;shop&lt;/i&gt;", self.text(1_000, "credit"))


if __name__ == "__main__":
    unittest.main()
