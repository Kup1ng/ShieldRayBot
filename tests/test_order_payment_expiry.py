"""Unfinished receipt payments (orders and wallet top-ups): the 60-minute deadline, deletion, room at the limits, the bot."""

from __future__ import annotations

import asyncio
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bot.handlers import wallet as wallet_h
from app.db.models import Base, BotUser, DiscountCode, FunnelEvent, Order, Payment, WalletTransaction
from app.services import order_payment_expiry as expiry
from app.services.order_payment_expiry import (
    EXPIRED_PAYMENT_MESSAGE,
    NOTE_EXPIRED,
    UNFINISHED_PAYMENT_TTL,
    close_unfinished_payment,
    expire_overdue_payments,
    is_overdue,
)
from app.services.orders import approve_payment
from app.services.users import reset_shop_reseller_id, set_shop_reseller_id
from tests.pgtest import pg_engine
from tests.test_miniapp_order_payments import SECOND_CUSTOMER, SHOP_PLAN, OrderPaymentFixture
from tests.test_miniapp_shop_readonly import OTHER_SHOP, SHOP
from tests.test_miniapp_topup import MiniAppTopupTestCase

OVERDUE = UNFINISHED_PAYMENT_TTL + timedelta(minutes=5)
WITHIN = UNFINISHED_PAYMENT_TTL - timedelta(minutes=5)


class DeadlineRuleTests(unittest.TestCase):
    def payment(self, **kwargs) -> Payment:
        values = {"order_id": 1, "user_id": 1, "amount": 1, "method": "card", "status": "pending",
                  "is_wallet_topup": False, **kwargs}
        return Payment(**values)

    def test_card_and_gateway_link_payments_run_out_after_60_minutes(self) -> None:
        now = datetime.now(timezone.utc)
        self.assertEqual(UNFINISHED_PAYMENT_TTL, timedelta(minutes=60))
        for method in ("card", "gateway"):
            with self.subTest(method=method):
                self.assertFalse(is_overdue(self.payment(method=method, created_at=now - WITHIN), now))
                self.assertTrue(is_overdue(self.payment(method=method, created_at=now - OVERDUE), now))

    def test_crypto_follows_its_quote_and_falls_back_to_60_minutes(self) -> None:
        now = datetime.now(timezone.utc)
        quoted_soon = self.payment(method="crypto", created_at=now, crypto_quote_expires_at=now - timedelta(minutes=1))
        quoted_later = self.payment(method="crypto", created_at=now - OVERDUE,
                                    crypto_quote_expires_at=now + timedelta(minutes=5))
        self.assertTrue(is_overdue(quoted_soon, now))
        self.assertFalse(is_overdue(quoted_later, now))
        self.assertTrue(is_overdue(self.payment(method="crypto", created_at=now - OVERDUE), now))

    def test_provider_settled_and_receipted_payments_never_run_out(self) -> None:
        old = datetime.now(timezone.utc) - timedelta(days=3)
        for kwargs in ({"method": "psp"}, {"method": "bbc"}, {"method": "stars"},
                       {"receipt_file_id": "card_auto:awaiting:1"}, {"receipt_file_id": "file-1"}):
            with self.subTest(kwargs=kwargs):
                self.assertFalse(is_overdue(self.payment(created_at=old, **kwargs)))


class ExpiryFixture(OrderPaymentFixture):
    async def started(self, **body) -> dict:
        response = await self.pay(**body)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    async def age(self, *payment_ids: int, by: timedelta = OVERDUE) -> None:
        async with self.Session() as session:
            await session.execute(
                update(Payment).where(Payment.id.in_(payment_ids)).values(created_at=datetime.now(timezone.utc) - by)
            )
            await session.commit()

    async def sweep(self, **kwargs) -> int:
        async with self.Session() as session:
            return await expire_overdue_payments(session, **kwargs)

    async def payment(self, payment_id: int) -> Payment | None:
        async with self.Session() as session:
            return await session.get(Payment, payment_id)

    async def order(self, order_id: int) -> Order | None:
        async with self.Session() as session:
            return await session.get(Order, order_id)

    async def open_payment(
        self, *, user_id: int = 10, shop: int | None = SHOP, method: str = "card", order_status: str = "awaiting_receipt",
        receipt: str | None = None, age: timedelta = timedelta(0), quote_expires: datetime | None = None,
    ) -> tuple[int, int]:
        """An order and its pending payment written directly, ``age`` old."""
        async with self.Session() as session:
            order = Order(user_id=user_id, plan_id=SHOP_PLAN, reseller_id=shop, amount=5_000, status=order_status)
            session.add(order)
            await session.flush()
            payment = Payment(
                order_id=order.id, user_id=user_id, amount=5_000, method=method, status="pending",
                receipt_file_id=receipt, created_at=datetime.now(timezone.utc) - age,
                crypto_quote_expires_at=quote_expires,
            )
            session.add(payment)
            await session.commit()
            return int(payment.id), int(order.id)


class DeletionTests(ExpiryFixture):
    async def test_overdue_card_payment_is_deleted_with_its_order_once(self) -> None:
        started = await self.started()
        payment_id, order_id = started["payment"]["id"], started["order_id"]
        await self.age(payment_id, by=WITHIN)
        self.assertEqual(await self.sweep(), 0, "a payment within its 60 minutes is not touched")
        await self.age(payment_id)
        self.assertEqual(await self.sweep(), 1)
        self.assertEqual(await self.sweep(), 0, "a second run changes nothing")
        self.assertIsNone(await self.payment(payment_id))
        self.assertIsNone(await self.order(order_id))
        async with self.Session() as session:
            self.assertFalse(await close_unfinished_payment(session, payment_id, note=NOTE_EXPIRED))
            events = list(await session.scalars(select(FunnelEvent).where(FunnelEvent.user_id == 10)))
        self.assertTrue(events, "the funnel history stays")
        self.assertEqual({e.order_id for e in events}, {None}, "its reference to the deleted order is cleared")

    async def test_deleting_releases_the_discount_code_the_order_held(self) -> None:
        async with self.Session() as session:
            session.add(DiscountCode(code="OFF", percent=20, used_count=1))
            order = Order(user_id=10, plan_id=SHOP_PLAN, reseller_id=SHOP, amount=4_000, discount_amount=1_000,
                          discount_code="OFF", status="pending")
            session.add(order)
            await session.commit()
            order_id = int(order.id)
        payment_id = (await self.started(order_id=order_id, price=4_000))["payment"]["id"]
        await self.age(payment_id)
        self.assertEqual(await self.sweep(), 1)
        self.assertIsNone(await self.order(order_id))
        async with self.Session() as session:
            code = await session.scalar(select(DiscountCode).where(DiscountCode.code == "OFF"))
        self.assertEqual(code.used_count, 0)

    async def test_crypto_payment_runs_out_with_its_quote(self) -> None:
        soon, soon_order = await self.open_payment(method="crypto", quote_expires=datetime.now(timezone.utc) - timedelta(minutes=1))
        later, _ = await self.open_payment(method="crypto", age=OVERDUE,
                                           quote_expires=datetime.now(timezone.utc) + timedelta(minutes=10))
        unquoted, _ = await self.open_payment(method="crypto", age=OVERDUE)
        self.assertEqual(await self.sweep(), 2)
        self.assertIsNone(await self.payment(soon))
        self.assertIsNone(await self.order(soon_order))
        self.assertEqual((await self.payment(later)).status, "pending")
        self.assertIsNone(await self.payment(unquoted))

    async def test_payload_carries_no_deadline(self) -> None:
        for method, dest in (("card", "c2"), ("crypto", None)):
            with self.subTest(method=method):
                self.assertNotIn("expires_at", (await self.started(method=method, dest_id=dest))["payment"])

    async def test_an_order_that_had_a_rejected_receipt_is_kept_as_cancelled(self) -> None:
        payment_id, order_id = await self.open_payment(age=OVERDUE)
        async with self.Session() as session:
            session.add(Payment(order_id=order_id, user_id=10, amount=5_000, method="card", status="rejected",
                                receipt_file_id="old-receipt"))
            await session.commit()
        self.assertEqual(await self.sweep(), 1)
        self.assertEqual((await self.order(order_id)).status, "cancelled")
        self.assertEqual((await self.payment(payment_id)).status, "rejected")

    async def test_an_order_the_purge_must_keep_stays_cancelled(self) -> None:
        payment_id, order_id = await self.open_payment(age=OVERDUE)
        with patch.object(expiry, "delete_unfinished_order", AsyncMock(return_value=False)):
            self.assertEqual(await self.sweep(), 1)
        self.assertEqual((await self.order(order_id)).status, "cancelled")
        self.assertEqual((await self.payment(payment_id)).status, "rejected")


class LazyExpiryTests(ExpiryFixture):
    async def test_status_reads_an_overdue_payment_as_expired(self) -> None:
        started = await self.started()
        payment_id = started["payment"]["id"]
        await self.age(payment_id)
        body = (await self.status(payment_id)).json()
        self.assertEqual((body["status"], body["message"]), ("expired", EXPIRED_PAYMENT_MESSAGE))
        self.assertIsNone(await self.order(started["order_id"]))

    async def test_receipt_after_the_deadline_is_refused_with_the_clear_message(self) -> None:
        payment_id = (await self.started())["payment"]["id"]
        await self.age(payment_id)
        response = await self.upload(payment_id)
        self.assertEqual((response.status_code, response.json()["detail"]), (409, EXPIRED_PAYMENT_MESSAGE))
        self.assertEqual(self.bot.sent, [], "nothing reaches the customer's chat or the reviewers")
        self.assertIsNone(await self.payment(payment_id))

    async def test_receipt_that_loses_the_race_to_the_sweep_gets_the_clear_message(self) -> None:
        payment_id = (await self.started())["payment"]["id"]

        async def sweep_first(*_a, **_k):
            async with self.Session() as session:
                self.assertTrue(await close_unfinished_payment(session, payment_id, note=NOTE_EXPIRED))
            return None

        with patch("app.services.receipts.download_receipt_sha256", AsyncMock(side_effect=sweep_first)):
            response = await self.upload(payment_id)
        self.assertEqual((response.status_code, response.json()["detail"]), (409, EXPIRED_PAYMENT_MESSAGE))
        self.assertIsNone(await self.payment(payment_id))
        self.notify_pending.assert_not_awaited()

    async def test_receipt_and_expiry_at_once_have_exactly_one_winner(self) -> None:
        started = await self.started()
        payment_id = started["payment"]["id"]

        async def expire() -> bool:
            async with self.Session() as session:
                return await close_unfinished_payment(session, payment_id, note=NOTE_EXPIRED)

        upload, closed = await asyncio.gather(self.upload(payment_id), expire())
        payment = await self.payment(payment_id)
        order = await self.order(started["order_id"])
        if closed:
            self.assertEqual((upload.status_code, upload.json()["detail"]), (409, EXPIRED_PAYMENT_MESSAGE))
            self.assertEqual((payment, order), (None, None))
        else:
            self.assertEqual(upload.status_code, 200, upload.text)
            self.assertEqual((payment.status, order.status), ("pending", "awaiting_approval"))
            self.assertIsNotNone(payment.receipt_file_id)

    async def test_a_payment_with_a_receipt_waiting_for_review_is_never_touched(self) -> None:
        started = await self.started()
        payment_id = started["payment"]["id"]
        self.assertEqual((await self.upload(payment_id)).status_code, 200)
        await self.age(payment_id, by=timedelta(days=2))
        self.assertEqual(await self.sweep(), 0)
        self.assertEqual((await self.payment(payment_id)).status, "pending")
        self.assertEqual((await self.order(started["order_id"])).status, "awaiting_approval")


class ApprovalRaceTests(ExpiryFixture):
    async def approve(self, payment_id: int):
        async with self.Session() as session:
            return await approve_payment(session, await session.get(Payment, payment_id), 1)

    async def test_an_expired_payment_cannot_be_approved(self) -> None:
        started = await self.started()
        payment_id = started["payment"]["id"]
        await self.age(payment_id)
        async with self.Session() as reviewer:
            loaded = await reviewer.get(Payment, payment_id)
            await reviewer.commit()
            self.assertEqual(await self.sweep(), 1)
            with self.assertRaises(ValueError):
                await approve_payment(reviewer, loaded, 1)
        self.assertIsNone(await self.order(started["order_id"]))

    async def test_an_approved_payment_is_never_expired(self) -> None:
        started = await self.started()
        payment_id = started["payment"]["id"]
        await self.approve(payment_id)
        await self.age(payment_id)
        self.assertEqual(await self.sweep(), 0)
        self.assertEqual((await self.payment(payment_id)).status, "approved")
        self.assertEqual((await self.order(started["order_id"])).status, "delivered")

    async def test_approval_and_expiry_at_once_have_exactly_one_winner(self) -> None:
        started = await self.started()
        payment_id = started["payment"]["id"]
        await self.age(payment_id)
        reviewer = self.Session()
        loaded = await reviewer.get(Payment, payment_id)
        await reviewer.commit()

        async def expire() -> bool:
            async with self.Session() as session:
                return await close_unfinished_payment(session, payment_id, note=NOTE_EXPIRED)

        approved, closed = await asyncio.gather(approve_payment(reviewer, loaded, 1), expire(), return_exceptions=True)
        await reviewer.close()
        payment = await self.payment(payment_id)
        order = await self.order(started["order_id"])
        if closed is True:
            self.assertIsInstance(approved, ValueError)
            self.assertEqual((payment, order), (None, None))
        else:
            self.assertIs(closed, False)
            self.assertEqual((payment.status, order.status), ("approved", "delivered"))


class UntouchedPaymentTests(ExpiryFixture):
    async def test_gateway_and_card_auto_payments_never_expire(self) -> None:
        psp, psp_order = await self.open_payment(method="psp", age=OVERDUE)
        bbc, _ = await self.open_payment(method="bbc", age=OVERDUE)
        card_auto, _ = await self.open_payment(receipt="card_auto:awaiting:1", age=OVERDUE)
        self.assertEqual(await self.sweep(), 0)
        for payment_id in (psp, bbc, card_auto):
            self.assertEqual((await self.payment(payment_id)).status, "pending")
        self.assertEqual((await self.order(psp_order)).status, "awaiting_receipt")

    async def test_a_paid_order_keeps_its_rows_when_a_leftover_payment_expires(self) -> None:
        async with self.Session() as session:
            order = Order(user_id=10, plan_id=SHOP_PLAN, reseller_id=SHOP, amount=5_000, status="paid")
            session.add(order)
            await session.flush()
            approved = Payment(order_id=order.id, user_id=10, amount=5_000, method="card", status="approved",
                               receipt_file_id="file-x")
            leftover = Payment(order_id=order.id, user_id=10, amount=5_000, method="crypto", status="pending",
                               created_at=datetime.now(timezone.utc) - OVERDUE)
            session.add_all([approved, leftover])
            await session.commit()
            ids = (int(order.id), int(approved.id), int(leftover.id))
        self.assertEqual(await self.sweep(), 1)
        self.assertEqual((await self.order(ids[0])).status, "paid")
        self.assertEqual((await self.payment(ids[1])).status, "approved")
        self.assertEqual((await self.payment(ids[2])).status, "rejected")

    async def test_a_delivered_order_is_never_cancelled_or_deleted(self) -> None:
        payment_id, order_id = await self.open_payment(order_status="delivered", age=OVERDUE)
        self.assertEqual(await self.sweep(), 1)
        self.assertEqual((await self.order(order_id)).status, "delivered")
        self.assertEqual((await self.payment(payment_id)).status, "rejected")

    async def test_sweep_leaves_payments_within_their_deadline_in_every_shop(self) -> None:
        theirs, _ = await self.open_payment(user_id=11, age=WITHIN)
        other_shop, _ = await self.open_payment(shop=OTHER_SHOP)
        platform, _ = await self.open_payment(shop=None, age=OVERDUE)
        self.assertEqual(await self.sweep(), 1)
        self.assertEqual((await self.payment(theirs)).status, "pending")
        self.assertEqual((await self.payment(other_shop)).status, "pending")
        self.assertIsNone(await self.payment(platform))


class SweepBatchTests(ExpiryFixture):
    async def test_sweep_is_bounded_per_run_and_finishes_on_the_next(self) -> None:
        ids = [(await self.open_payment(age=OVERDUE))[0] for _ in range(5)]
        self.assertEqual(await self.sweep(batch=2, max_batches=2), 4)
        self.assertEqual([await self.payment(i) is None for i in ids], [True] * 4 + [False])
        self.assertEqual(await self.sweep(batch=2, max_batches=2), 1)

    async def test_one_bad_row_does_not_stop_the_sweep(self) -> None:
        ids = [(await self.open_payment(age=OVERDUE))[0] for _ in range(3)]
        real = expiry.close_unfinished_payment

        async def flaky(session, payment_id, **kwargs):
            if payment_id == ids[1]:
                raise RuntimeError("broken row")
            return await real(session, payment_id, **kwargs)

        with patch.object(expiry, "close_unfinished_payment", flaky), self.assertLogs(expiry.logger, "ERROR"):
            self.assertEqual(await self.sweep(), 2)
        self.assertEqual([await self.payment(i) is None for i in ids], [True, False, True])


class PurchaseRoomTests(ExpiryFixture):
    async def test_the_oldest_unfinished_order_is_deleted_and_the_purchase_goes_through(self) -> None:
        oldest = await self.started()
        for _ in range(2):
            await self.started()
        newest = await self.started()
        self.assertIsNone(await self.payment(oldest["payment"]["id"]))
        self.assertIsNone(await self.order(oldest["order_id"]))
        self.assertEqual((await self.payment(newest["payment"]["id"])).status, "pending")

    async def test_overdue_payments_are_closed_before_any_fresh_one(self) -> None:
        first = (await self.started())["payment"]["id"]
        second = (await self.started())["payment"]["id"]
        third = (await self.started())["payment"]["id"]
        await self.age(third)
        await self.started()
        self.assertEqual([await self.payment(i) is None for i in (first, second, third)], [False, False, True])

    async def test_a_gateway_payment_is_never_cancelled_and_the_purchase_still_goes_through(self) -> None:
        psp = [(await self.open_payment(method="psp"))[0] for _ in range(3)]
        with self.assertLogs(expiry.logger, "WARNING"):
            started = await self.started()
        self.assertEqual([(await self.payment(i)).status for i in psp], ["pending"] * 3)
        self.assertEqual((await self.payment(started["payment"]["id"])).status, "pending")

    async def test_room_is_made_only_from_the_customers_own_payments_in_this_shop(self) -> None:
        theirs = (await self.started(telegram_id=SECOND_CUSTOMER))["payment"]["id"]
        other_shop, _ = await self.open_payment(shop=OTHER_SHOP)
        mine = [(await self.started())["payment"]["id"] for _ in range(4)]
        self.assertEqual((await self.payment(theirs)).status, "pending", "another customer's payment is untouched")
        self.assertEqual((await self.payment(other_shop)).status, "pending", "another shop's payment is untouched")
        self.assertEqual([await self.payment(i) is None for i in mine], [True, False, False, False])


class TopupExpiryTests(MiniAppTopupTestCase):
    async def sweep(self) -> int:
        async with self.Session() as session:
            return await expire_overdue_payments(session)

    async def topup(self, *, method: str = "card", receipt: str | None = None, age: timedelta = OVERDUE,
                    user_id: int = 1) -> int:
        async with self.Session() as session:
            payment = Payment(user_id=user_id, amount=100_000, method=method, status="pending", is_wallet_topup=True,
                              receipt_file_id=receipt, created_at=datetime.now(timezone.utc) - age)
            session.add(payment)
            await session.commit()
            return int(payment.id)

    async def exists(self, payment_id: int) -> bool:
        async with self.Session() as session:
            return await session.get(Payment, payment_id) is not None

    async def wallet_rows(self) -> int:
        async with self.Session() as session:
            return int(await session.scalar(select(func.count()).select_from(WalletTransaction)))

    async def test_overdue_receipt_top_ups_are_deleted_without_touching_the_wallet(self) -> None:
        card, gateway, crypto = [await self.topup(method=m) for m in ("card", "gateway", "crypto")]
        fresh = await self.topup(age=WITHIN, user_id=2)
        self.assertEqual(await self.sweep(), 3)
        self.assertEqual([await self.exists(i) for i in (card, gateway, crypto, fresh)], [False, False, False, True])
        self.assertEqual((await self.wallet(), await self.wallet(2), await self.wallet_rows()), (0, 0, 0))

    async def test_a_top_up_with_a_receipt_or_settled_by_a_provider_is_never_touched(self) -> None:
        kept = [
            await self.topup(receipt="file-1", age=timedelta(days=2)),
            await self.topup(receipt="card_auto:awaiting:9"),
            await self.topup(method="psp"),
        ]
        self.assertEqual(await self.sweep(), 0)
        self.assertEqual([await self.exists(i) for i in kept], [True] * 3)

    async def test_a_receipt_for_an_expired_top_up_gets_the_clear_message(self) -> None:
        payment_id = (await self.start()).json()["topup"]["payment_id"]
        async with self.Session() as session:
            await session.execute(update(Payment).where(Payment.id == payment_id)
                                  .values(created_at=datetime.now(timezone.utc) - OVERDUE))
            await session.commit()
        response = await self.upload(payment_id)
        self.assertEqual((response.status_code, response.json()["detail"]), (400, EXPIRED_PAYMENT_MESSAGE))
        self.assertEqual(self.bot.sent, [])
        self.assertFalse(await self.exists(payment_id))
        self.assertEqual(await self.wallet(), 0)


class BotReceiptDeadlineTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.Session() as setup:
            self.user = BotUser(id=1, telegram_id=9501, referral_code="R9501")
            setup.add(self.user)
            await setup.flush()
            order = Order(user_id=1, amount=100, status="awaiting_receipt")
            setup.add(order)
            await setup.flush()
            self.order_id = int(order.id)
            setup.add(Payment(id=1, order_id=order.id, user_id=1, amount=100, method="card", status="pending"))
            await setup.commit()
        self.session = self.Session()
        self.token = set_shop_reseller_id(None)
        self.state = FSMContext(MemoryStorage(), StorageKey(bot_id=1, chat_id=9501, user_id=9501))

    async def asyncTearDown(self) -> None:
        reset_shop_reseller_id(self.token)
        await self.session.close()
        await self.engine.dispose()

    async def send_photo(self, submit: AsyncMock) -> MagicMock:
        message = MagicMock()
        message.photo = [SimpleNamespace(file_id="photo-1", file_unique_id="u1")]
        message.from_user = SimpleNamespace(id=9501)
        message.answer = AsyncMock()
        with (
            patch.object(wallet_h, "submit_receipt", submit),
            patch.object(wallet_h, "retire_prompt_buttons", AsyncMock()),
            patch("app.bot.menu_nav.clear_checkout_nav", AsyncMock()),
        ):
            await wallet_h.generic_receipt(message, self.session, self.user, self.state)
        return message

    async def rows(self) -> tuple[Payment | None, Order | None]:
        async with self.Session() as session:
            return await session.get(Payment, 1), await session.get(Order, self.order_id)

    async def test_photo_after_the_deadline_gets_the_notice_and_the_order_is_deleted(self) -> None:
        await self.session.execute(update(Payment).values(created_at=datetime.now(timezone.utc) - OVERDUE))
        await self.session.commit()
        submit = AsyncMock(return_value=None)
        message = await self.send_photo(submit)
        submit.assert_not_awaited()
        self.assertIn(EXPIRED_PAYMENT_MESSAGE, message.answer.await_args.args[0])
        self.assertEqual(await self.rows(), (None, None))

    async def test_photo_that_loses_the_race_gets_the_notice_instead_of_an_error(self) -> None:
        async def closed_meanwhile(*_a, **_k):
            async with self.Session() as session:
                await close_unfinished_payment(session, 1, note=NOTE_EXPIRED)
            raise ValueError("این پرداخت قابل بروزرسانی نیست")

        message = await self.send_photo(AsyncMock(side_effect=closed_meanwhile))
        self.assertIn(EXPIRED_PAYMENT_MESSAGE, message.answer.await_args.args[0])
        self.assertEqual(await self.rows(), (None, None))

    async def test_photo_for_an_overdue_top_up_gets_the_notice(self) -> None:
        async with self.Session() as session:
            await session.execute(update(Payment).values(status="approved"))
            session.add(Payment(id=2, user_id=1, amount=100, method="card", status="pending", is_wallet_topup=True,
                                created_at=datetime.now(timezone.utc) - OVERDUE))
            await session.commit()
        submit = AsyncMock(return_value=None)
        message = await self.send_photo(submit)
        submit.assert_not_awaited()
        self.assertIn(EXPIRED_PAYMENT_MESSAGE, message.answer.await_args.args[0])
        async with self.Session() as session:
            self.assertIsNone(await session.get(Payment, 2))

    async def test_photo_within_the_deadline_goes_to_review(self) -> None:
        submit = AsyncMock(return_value=None)
        message = await self.send_photo(submit)
        submit.assert_awaited_once()
        message.answer.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
