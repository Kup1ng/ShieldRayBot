"""A customer or a shop is turned off with every panel service, and back on exactly as before."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import (
    AccountHold,
    AccountHoldItem,
    Base,
    BotUser,
    BotUserShop,
    ResellerProfile,
    ServiceFreeze,
    UserService,
)
from app.services.account_hold_actions import (
    HoldPanel,
    HoldRow,
    HoldView,
    customer_hold_panel,
    customer_hold_rows,
    disable_customer,
    disable_shop,
    enable_customer,
    enable_shop,
    shop_hold_panel,
    shop_hold_rows,
)
from app.services.account_hold_guard import (
    HELD_REFUSAL,
    UNBLOCK_REFUSAL,
    assert_service_not_held,
    defer_reenable_to_holds,
)
from app.services.account_hold_payload import panel_hold_payload, row_hold_fields
from app.services.account_hold_runner import run_hold, run_unfinished_holds
from app.services.pasarguard import PasarGuardError
from app.services.shop_customer_block import set_shop_block
from app.services.table_bulk import bulk_toggle_block
from tests.postgres_support import scoped_async_engine

SHOP_A, SHOP_B = 81, 82
CUSTOMER, OTHER = 101, 102
OWNER = {"role": "admin", "id": 1, "username": "root", "web_owner": True}
REASON = "تخلف از قوانین"
SHOP_REASON = "بدهی پرداخت نشده"


def shop_staff(shop_id: int, perms: list[str] | None = None) -> dict:
    return {
        "role": "reseller", "bot_user_id": shop_id, "id": shop_id, "username": f"shop{shop_id}",
        "permissions": ["accounts_disable", "customers_block"] if perms is None else perms,
    }


class FakePanel:
    """Panel users in memory; ``flaky`` users time out once on their next write."""

    def __init__(self) -> None:
        self.users: dict[int, dict] = {}
        self.flaky: set[int] = set()
        self.writes: list[tuple[int, bool]] = []

    def add_user(self, uid: int, status: str = "active") -> None:
        self.users[uid] = {"id": uid, "status": status}

    async def get_user_by_id(self, uid: int) -> dict:
        if uid not in self.users:
            raise PasarGuardError("gone", 404)
        return dict(self.users[uid])

    async def set_disabled_by_id(self, uid: int, disabled: bool) -> dict:
        if uid not in self.users:
            raise PasarGuardError("gone", 404)
        self.writes.append((uid, disabled))
        self.users[uid]["status"] = "disabled" if disabled else "active"
        if uid in self.flaky:
            self.flaky.discard(uid)
            # The write lands but the answer is lost: the outcome is unknown to the caller.
            raise httpx.ReadTimeout("slow")
        return dict(self.users[uid])

    def status(self, uid: int) -> str:
        return self.users[uid]["status"]


class HoldHarness(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = scoped_async_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        self.panel = FakePanel()
        self.notices: list[dict] = []
        self.synced: list[tuple[int, bool]] = []

        async def record_notice(session, **kw):
            self.notices.append({"user": int(kw["user"].id), "event": kw["event"], "reason": kw.get("reason"),
                                 "shop_id": kw.get("shop_id")})
            return {"subject": True, "admins": False}

        async def record_sync(profile):
            self.synced.append((int(profile.user_id), bool(profile.is_active)))

        self.patches = [
            patch("app.services.account_hold_actions.run_job_now", return_value=False),
            patch("app.services.notifications.notify_account_edit", new=record_notice),
            patch("app.services.reseller_bots.sync_reseller_bot_runtime", new=record_sync),
        ]
        for p in self.patches:
            p.start()
        await self._seed()

    async def asyncTearDown(self) -> None:
        for p in self.patches:
            p.stop()
        await self.engine.dispose()

    async def _seed(self) -> None:
        async with self.Session() as session:
            for shop in (SHOP_A, SHOP_B):
                session.add(BotUser(id=shop, telegram_id=shop * 10, referral_code=f"s{shop}", role="reseller"))
            session.add_all([
                BotUser(id=CUSTOMER, telegram_id=1010, referral_code="c101", reseller_id=SHOP_A),
                BotUser(id=OTHER, telegram_id=1020, referral_code="c102", reseller_id=SHOP_B),
            ])
            await session.flush()
            for shop in (SHOP_A, SHOP_B):
                session.add(ResellerProfile(user_id=shop, is_active=True))
            session.add_all([
                UserService(id=1, bot_user_id=CUSTOMER, shop_id=SHOP_A, pg_user_id=501, pg_username="a1"),
                UserService(id=2, bot_user_id=CUSTOMER, shop_id=SHOP_A, pg_user_id=502, pg_username="a2"),
                UserService(id=3, bot_user_id=CUSTOMER, shop_id=SHOP_B, pg_user_id=503, pg_username="b1"),
                UserService(id=4, bot_user_id=OTHER, shop_id=SHOP_A, pg_user_id=504, pg_username="o1"),
                UserService(id=5, bot_user_id=CUSTOMER, shop_id=SHOP_A, pg_user_id=505, pg_username="gone",
                            is_cancelled=True),
            ])
            session.add(BotUserShop(bot_user_id=CUSTOMER, shop_id=SHOP_A))
            await session.commit()
        for uid in (501, 502, 503, 504, 505):
            self.panel.add_user(uid)

    async def _run_all(self) -> None:
        for _ in range(3):
            await run_unfinished_holds(self.Session, self.panel)

    async def _disable_customer(self, staff: dict, customer_id: int = CUSTOMER) -> None:
        async with self.Session() as session:
            await disable_customer(session, staff, customer_id, REASON)
        await self._run_all()

    async def _enable_customer(self, staff: dict, customer_id: int = CUSTOMER) -> None:
        async with self.Session() as session:
            await enable_customer(session, staff, customer_id)
        await self._run_all()

    async def _disable_shop(self, staff: dict, shop: int) -> None:
        async with self.Session() as session:
            await disable_shop(session, staff, shop, SHOP_REASON)
        await self._run_all()

    async def _enable_shop(self, staff: dict, shop: int) -> None:
        async with self.Session() as session:
            await enable_shop(session, staff, shop)
        await self._run_all()

    async def _holds(self) -> list[AccountHold]:
        async with self.Session() as session:
            return list(await session.scalars(select(AccountHold).order_by(AccountHold.id)))

    async def _user(self, user_id: int) -> BotUser:
        async with self.Session() as session:
            return await session.get(BotUser, user_id)

    async def _profile(self, shop: int) -> ResellerProfile:
        async with self.Session() as session:
            return await session.scalar(select(ResellerProfile).where(ResellerProfile.user_id == shop))

    async def _membership_blocked(self, user_id: int, shop_id: int) -> bool:
        async with self.Session() as session:
            row = await session.scalar(
                select(BotUserShop).where(BotUserShop.bot_user_id == user_id, BotUserShop.shop_id == shop_id)
            )
            return bool(row and row.is_blocked)


class CustomerHoldTests(HoldHarness):
    async def test_owner_disables_every_service_and_release_restores_them(self) -> None:
        await self._disable_customer(OWNER)
        self.assertTrue((await self._user(CUSTOMER)).is_blocked)
        self.assertEqual([self.panel.status(u) for u in (501, 502, 503)], ["disabled"] * 3)
        self.assertEqual(self.panel.status(504), "active")  # another customer
        self.assertEqual(self.panel.status(505), "active")  # a cancelled service is not part of the hold
        self.assertEqual((await self._holds())[0].status, "held")

        await self._enable_customer(OWNER)
        self.assertFalse((await self._user(CUSTOMER)).is_blocked)
        self.assertEqual([self.panel.status(u) for u in (501, 502, 503)], ["active"] * 3)
        self.assertEqual((await self._holds())[0].status, "released")

    async def test_shop_staff_reach_only_their_own_shop_services(self) -> None:
        await self._disable_customer(shop_staff(SHOP_A))
        self.assertEqual([self.panel.status(u) for u in (501, 502)], ["disabled"] * 2)
        self.assertEqual(self.panel.status(503), "active")  # the customer's service in shop B
        self.assertTrue(await self._membership_blocked(CUSTOMER, SHOP_A))
        self.assertFalse((await self._user(CUSTOMER)).is_blocked)

    async def test_service_already_off_stays_off_after_release(self) -> None:
        self.panel.users[502]["status"] = "disabled"
        await self._disable_customer(OWNER)
        await self._enable_customer(OWNER)
        self.assertEqual(self.panel.status(501), "active")
        self.assertEqual(self.panel.status(502), "disabled")

    async def test_customer_blocked_before_the_hold_stays_blocked(self) -> None:
        async with self.Session() as session:
            (await session.get(BotUser, CUSTOMER)).is_blocked = True
            await session.commit()
        await self._disable_customer(OWNER)
        await self._enable_customer(OWNER)
        self.assertTrue((await self._user(CUSTOMER)).is_blocked)

    async def test_second_disable_is_refused_and_changes_nothing(self) -> None:
        await self._disable_customer(OWNER)
        with self.assertRaisesRegex(ValueError, "از قبل غیرفعال"):
            await self._disable_customer(OWNER)
        self.assertEqual(len(await self._holds()), 1)

    async def test_repeated_release_is_refused(self) -> None:
        await self._disable_customer(OWNER)
        await self._enable_customer(OWNER)
        with self.assertRaisesRegex(ValueError, "غیرفعال نیست"):
            await self._enable_customer(OWNER)

    async def test_lost_panel_answer_is_retried_with_the_same_call(self) -> None:
        self.panel.flaky.add(501)
        async with self.Session() as session:
            await disable_customer(session, OWNER, CUSTOMER, REASON)
        await run_unfinished_holds(self.Session, self.panel)
        self.assertEqual((await self._holds())[0].status, "applying")
        async with self.Session() as session:
            state = await session.scalar(select(AccountHoldItem.state).where(AccountHoldItem.pg_user_id == 501))
        self.assertEqual(state, "sending")  # not «skipped»: the hold owns it although the panel shows it off
        await self._run_all()
        self.assertEqual((await self._holds())[0].status, "held")
        await self._enable_customer(OWNER)
        self.assertEqual(self.panel.status(501), "active")

    async def test_removed_panel_user_does_not_block_the_hold(self) -> None:
        del self.panel.users[502]
        await self._disable_customer(OWNER)
        self.assertEqual((await self._holds())[0].status, "held")
        await self._enable_customer(OWNER)
        self.assertEqual((await self._holds())[0].status, "released")

    async def test_unreachable_panel_keeps_the_hold_applying_until_it_answers(self) -> None:
        async def down(_uid: int) -> dict:
            raise httpx.ConnectError("down")

        with patch.object(self.panel, "get_user_by_id", side_effect=down):
            await self._disable_customer(OWNER)
        self.assertEqual((await self._holds())[0].status, "applying")
        self.assertEqual(self.panel.writes, [])
        await self._run_all()
        self.assertEqual((await self._holds())[0].status, "held")
        self.assertEqual(self.panel.status(501), "disabled")

    async def test_staff_without_the_key_or_from_another_shop_are_refused(self) -> None:
        for staff in (shop_staff(SHOP_A, ["customers_block"]), shop_staff(SHOP_B)):
            with self.subTest(staff=staff["permissions"], shop=staff["bot_user_id"]):
                with self.assertRaises((PermissionError, ValueError)):
                    async with self.Session() as session:
                        await disable_customer(session, staff, CUSTOMER, REASON)
        self.assertEqual(await self._holds(), [])
        self.assertEqual(self.panel.writes, [])

    async def test_bare_admin_role_without_the_owner_marker_is_refused(self) -> None:
        with self.assertRaises(PermissionError):
            async with self.Session() as session:
                await disable_customer(session, {"role": "admin", "id": 1}, CUSTOMER, REASON)
        self.assertEqual(await self._holds(), [])

    async def test_owner_cannot_disable_a_protected_admin(self) -> None:
        async with self.Session() as session:
            (await session.get(BotUser, OTHER)).role = "admin"
            await session.commit()
        with self.assertRaisesRegex(ValueError, "ادمین"):
            async with self.Session() as session:
                await disable_customer(session, OWNER, OTHER, REASON)

    async def test_second_shop_cannot_release_or_see_the_first_shops_hold(self) -> None:
        await self._disable_customer(shop_staff(SHOP_A))
        with self.assertRaises((PermissionError, ValueError)):
            async with self.Session() as session:
                await enable_customer(session, shop_staff(SHOP_B), CUSTOMER)
        async with self.Session() as session:
            self.assertIsNone(await customer_hold_panel(session, shop_staff(SHOP_B), CUSTOMER))
            self.assertEqual(await customer_hold_rows(session, shop_staff(SHOP_B), [CUSTOMER]), {})
            self.assertEqual(await customer_hold_rows(session, OWNER, [CUSTOMER]), {})
            mine = await customer_hold_rows(session, shop_staff(SHOP_A), [CUSTOMER, OTHER])
        self.assertEqual(mine, {CUSTOMER: HoldRow("held", True)})
        self.assertEqual(self.panel.status(501), "disabled")

    async def test_shop_cannot_release_the_owners_hold(self) -> None:
        await self._disable_customer(OWNER)
        async with self.Session() as session:
            panel = await customer_hold_panel(session, shop_staff(SHOP_A), CUSTOMER)
        self.assertIsNotNone(panel)
        self.assertIsNone(panel.hold)  # the owner's hold is account-wide, not this shop's
        with self.assertRaisesRegex(ValueError, "غیرفعال نیست"):
            await self._enable_customer(shop_staff(SHOP_A))
        self.assertEqual(self.panel.status(501), "disabled")

    async def test_reason_is_required(self) -> None:
        with self.assertRaisesRegex(ValueError, "علت"):
            async with self.Session() as session:
                await disable_customer(session, OWNER, CUSTOMER, " ")
        self.assertEqual(await self._holds(), [])

    async def test_old_unblock_paths_cannot_lift_the_hold(self) -> None:
        await self._disable_customer(shop_staff(SHOP_A))
        with self.assertRaisesRegex(ValueError, UNBLOCK_REFUSAL[:20]):
            async with self.Session() as session:
                await set_shop_block(session, staff=shop_staff(SHOP_A), customer_id=CUSTOMER, blocked=False,
                                     reason="")
        self.assertTrue(await self._membership_blocked(CUSTOMER, SHOP_A))

    async def test_bulk_unblock_skips_a_held_customer(self) -> None:
        await self._disable_customer(OWNER)
        async with self.Session() as session:
            done, refused = await bulk_toggle_block(session, OWNER, [CUSTOMER], block=False)
        self.assertEqual((done, refused), (0, 1))
        self.assertTrue((await self._user(CUSTOMER)).is_blocked)

    async def test_renewal_of_a_held_service_is_refused(self) -> None:
        await self._disable_customer(OWNER)
        async with self.Session() as session:
            with self.assertRaisesRegex(ValueError, HELD_REFUSAL[:15]):
                await assert_service_not_held(session, 1)
            await assert_service_not_held(session, 4)  # another customer's service is free


class OverlapTests(HoldHarness):
    async def test_two_holds_on_one_user_keep_it_off_until_both_are_released(self) -> None:
        await self._disable_customer(shop_staff(SHOP_A))
        await self._disable_customer(OWNER)
        await self._enable_customer(shop_staff(SHOP_A))
        self.assertEqual(self.panel.status(501), "disabled")  # the owner's hold still covers it
        await self._enable_customer(OWNER)
        self.assertEqual(self.panel.status(501), "active")

    async def test_frozen_service_stays_off_at_release(self) -> None:
        await self._disable_customer(OWNER)
        async with self.Session() as session:
            session.add(ServiceFreeze(service_id=1, shop_id=SHOP_A, user_id=CUSTOMER, status="frozen",
                                      remaining_seconds=3600,
                                      resume_by=datetime.now(timezone.utc) + timedelta(days=1)))
            await session.commit()
        await self._enable_customer(OWNER)
        self.assertEqual(self.panel.status(501), "disabled")
        self.assertEqual(self.panel.status(502), "active")

    async def test_service_cancelled_while_held_stays_off_at_release(self) -> None:
        await self._disable_customer(OWNER)
        async with self.Session() as session:
            (await session.get(UserService, 2)).is_cancelled = True
            await session.commit()
        await self._enable_customer(OWNER)
        self.assertEqual(self.panel.status(501), "active")
        self.assertEqual(self.panel.status(502), "disabled")

    async def test_other_reenable_paths_hand_their_users_to_the_hold(self) -> None:
        self.panel.users[502]["status"] = "disabled"  # off for another reason before the hold
        await self._disable_customer(OWNER)
        async with self.Session() as session:
            held = await defer_reenable_to_holds(session, [501, 502, 504])
            await session.commit()
        self.assertEqual(held, {501, 502})
        await self._enable_customer(OWNER)
        self.assertEqual(self.panel.status(502), "active")  # the path that wanted it on is honoured


class ShopHoldTests(HoldHarness):
    async def test_owner_turns_off_the_shop_and_every_service_it_sold_then_back_on(self) -> None:
        await self._disable_shop(OWNER, SHOP_A)
        self.assertFalse((await self._profile(SHOP_A)).is_active)
        self.assertEqual([self.panel.status(u) for u in (501, 502, 504)], ["disabled"] * 3)
        self.assertEqual(self.panel.status(503), "active")  # sold by shop B
        self.assertTrue((await self._profile(SHOP_B)).is_active)
        self.assertEqual(self.synced, [(SHOP_A, False)])

        await self._enable_shop(OWNER, SHOP_A)
        self.assertTrue((await self._profile(SHOP_A)).is_active)
        self.assertEqual([self.panel.status(u) for u in (501, 502, 504)], ["active"] * 3)
        self.assertEqual(self.synced[-1], (SHOP_A, True))

    async def test_shop_staff_cannot_hold_any_shop(self) -> None:
        for staff, shop in ((shop_staff(SHOP_A), SHOP_B), (shop_staff(SHOP_A), SHOP_A)):
            with self.subTest(shop=shop):
                with self.assertRaises(PermissionError):
                    async with self.Session() as session:
                        await disable_shop(session, staff, shop, SHOP_REASON)
        async with self.Session() as session:
            self.assertIsNone(await shop_hold_panel(session, shop_staff(SHOP_A), SHOP_B))
            self.assertEqual(await shop_hold_rows(session, shop_staff(SHOP_A), [SHOP_A, SHOP_B]), {})
        self.assertEqual(await self._holds(), [])
        self.assertTrue((await self._profile(SHOP_B)).is_active)

    async def test_shop_disabled_before_the_hold_stays_off(self) -> None:
        async with self.Session() as session:
            profile = await session.scalar(select(ResellerProfile).where(ResellerProfile.user_id == SHOP_B))
            profile.is_active = False
            await session.commit()
        await self._disable_shop(OWNER, SHOP_B)
        await self._enable_shop(OWNER, SHOP_B)
        self.assertFalse((await self._profile(SHOP_B)).is_active)
        self.assertEqual(self.panel.status(503), "active")

    async def test_unknown_shop_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "نماینده"):
            async with self.Session() as session:
                await disable_shop(session, OWNER, CUSTOMER, SHOP_REASON)

    async def test_busy_lease_is_not_run_twice(self) -> None:
        async with self.Session() as session:
            await disable_customer(session, OWNER, CUSTOMER, REASON)
        async with self.Session() as session:
            hold = await session.scalar(select(AccountHold))
            hold.lease_token, hold.lease_until = "x" * 32, datetime.now(timezone.utc) + timedelta(minutes=5)
            await session.commit()
            hold_id = int(hold.id)
        self.assertIsNone(await run_hold(self.Session, self.panel, hold_id))
        self.assertEqual(self.panel.writes, [])


class AccountHoldRouteTests(HoldHarness):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        from fastapi import FastAPI

        from app.api.account_hold_pages import register_account_hold_pages
        from app.api.reseller_pages import register_reseller_pages

        self.staff = shop_staff(SHOP_A)

        async def get_db():
            async with self.Session() as session:
                yield session

        app = FastAPI()
        register_account_hold_pages(app, require_staff=lambda: self.staff, get_db=get_db)
        register_reseller_pages(app, require_admin=lambda: OWNER, get_db=get_db)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        await super().asyncTearDown()

    async def _post(self, path: str, **data: str) -> str:
        return (await self.client.post(path, data=data)).headers["location"]

    async def test_customer_route_disables_and_enables_within_the_shop(self) -> None:
        self.assertIn("ok=", await self._post(f"/users/{CUSTOMER}/account-hold", action="disable", reason="spam!"))
        await self._run_all()
        self.assertEqual(self.panel.status(501), "disabled")
        self.assertIn("err=", await self._post(f"/users/{OTHER}/account-hold", action="disable", reason="spam!"))
        self.assertIn("err=", await self._post(f"/users/{CUSTOMER}/account-hold", action="drop"))
        self.assertIn("ok=", await self._post(f"/users/{CUSTOMER}/account-hold", action="enable"))
        await self._run_all()
        self.assertEqual(self.panel.status(501), "active")

    async def test_out_of_range_id_is_rejected_before_any_query(self) -> None:
        response = await self.client.post("/users/99999999999/account-hold", data={"action": "disable"})
        self.assertEqual(response.status_code, 422)

    async def test_shop_route_refuses_shop_staff_and_lets_the_owner_act(self) -> None:
        self.assertIn("err=", await self._post(f"/resellers/{SHOP_B}/account-hold", action="disable", reason="debt!"))
        self.assertEqual(await self._holds(), [])
        self.staff = OWNER
        self.assertIn("ok=", await self._post(f"/resellers/{SHOP_B}/account-hold", action="disable", reason="debt!"))
        await self._run_all()
        self.assertEqual(self.panel.status(503), "disabled")

    async def test_saving_a_held_shop_keeps_it_off_and_a_reseller(self) -> None:
        await self._disable_shop(OWNER, SHOP_A)
        response = await self.client.post(f"/resellers/{SHOP_A}/edit", data={"is_active": "1"})
        self.assertIn("ok=", response.headers["location"])
        self.assertFalse((await self._profile(SHOP_A)).is_active)
        self.assertEqual((await self._user(SHOP_A)).role, "reseller")
        await self._enable_shop(OWNER, SHOP_A)
        self.assertTrue((await self._profile(SHOP_A)).is_active)


class HoldPayloadTests(HoldHarness):
    """The JSON the React screens read: list row fields and the edit screen section."""

    async def test_list_rows_offer_disable_then_enable_only_to_the_shop_that_placed_it(self) -> None:
        self.assertEqual(row_hold_fields(None, may_hold=True), {"account_hold": None, "account_hold_ops": ["disable"]})
        self.assertEqual(row_hold_fields(None, may_hold=False), {"account_hold": None, "account_hold_ops": []})
        await self._disable_customer(shop_staff(SHOP_A))
        async with self.Session() as session:
            row = (await customer_hold_rows(session, shop_staff(SHOP_A), [CUSTOMER]))[CUSTOMER]
        self.assertEqual(row_hold_fields(row, may_hold=True),
                         {"account_hold": {"status": "held", "releasable": True}, "account_hold_ops": ["enable"]})
        self.assertEqual(row_hold_fields(HoldRow("releasing", True), may_hold=True)["account_hold_ops"], [])
        self.assertEqual(row_hold_fields(HoldRow("held", False), may_hold=True)["account_hold_ops"], [])

    async def test_edit_section_counts_what_the_hold_turned_off(self) -> None:
        self.panel.users[502]["status"] = "disabled"
        await self._disable_customer(OWNER)
        async with self.Session() as session:
            section = panel_hold_payload(await customer_hold_panel(session, OWNER, CUSTOMER))
        self.assertEqual(section["scope"], "platform")
        self.assertEqual(section["ops"], ["enable"])
        self.assertEqual(section["hold"]["status"], "held")
        self.assertEqual(section["hold"]["reason"], REASON)
        self.assertEqual((section["hold"]["turned_off"], section["hold"]["already_off"], section["hold"]["waiting"]),
                         (2, 1, 0))
        self.assertIsNone(panel_hold_payload(None))
        shop_section = panel_hold_payload(HoldPanel(None, False))
        self.assertEqual((shop_section["scope"], shop_section["ops"], shop_section["hold"]), ("shop", ["disable"], None))

    async def test_users_list_and_edit_payloads_carry_the_hold(self) -> None:
        from app.services.panel_users_payload import user_edit_payload, users_list_payload
        from app.services.user_edit_view import load_user_edit_view
        from app.services.users_list_view import load_users_list

        await self._disable_customer(shop_staff(SHOP_A))
        async with self.Session() as session:
            customer = await session.get(BotUser, CUSTOMER)
            listing = users_list_payload(await load_users_list(
                session, shop_staff(SHOP_A), search=None, filter_raw=None, uid_raw=None, color_raw=None
            ))
            edit = user_edit_payload(await load_user_edit_view(session, shop_staff(SHOP_A), customer))
            other_shop = await load_users_list(
                session, shop_staff(SHOP_B), search=None, filter_raw=None, uid_raw=None, color_raw=None
            )
        self.assertTrue(listing["can"]["account_hold"])
        row = next(r for r in listing["rows"] if r["id"] == CUSTOMER)
        self.assertEqual(row["account_hold"], {"status": "held", "releasable": True})
        self.assertEqual(row["account_hold_ops"], ["enable"])
        self.assertEqual(edit["account_hold"]["hold"]["status"], "held")
        self.assertEqual(edit["account_hold"]["scope"], "shop")
        self.assertEqual(other_shop.holds, {})

    async def test_owner_list_row_offers_release_instead_of_unblock(self) -> None:
        from app.services.panel_users_payload import users_list_payload
        from app.services.users_list_view import load_users_list

        async with self.Session() as session:
            session.add(BotUserShop(bot_user_id=CUSTOMER, shop_id=None))  # a platform customer too
            await session.commit()
        await self._disable_customer(OWNER)
        async with self.Session() as session:
            listing = users_list_payload(await load_users_list(
                session, OWNER, search=None, filter_raw=None, uid_raw=None, color_raw=None
            ))
        row = next(r for r in listing["rows"] if r["id"] == CUSTOMER)
        self.assertTrue(row["is_blocked"])
        self.assertEqual(row["account_hold_ops"], ["enable"])
        self.assertNotIn("unblock", row["bulk_ops"])

    async def test_reseller_list_and_edit_payloads_carry_the_shop_hold(self) -> None:
        from app.api.reseller_pages import MINIAPP_STATUS_TEXT
        from app.services.reseller_panel_edit import edit_payload
        from app.services.reseller_panel_list import ListQuery, list_payload

        await self._disable_shop(OWNER, SHOP_A)
        async with self.Session() as session:
            listing = await list_payload(session, ListQuery.parse(None, None, None), staff=OWNER)
            edit = await edit_payload(session, SHOP_A, miniapp_status_text=MINIAPP_STATUS_TEXT, staff=OWNER)
        rows = {r["user_id"]: r for r in listing["rows"]}
        self.assertTrue(listing["can"]["account_hold"])
        self.assertEqual(rows[SHOP_A]["account_hold"], {"status": "held", "releasable": True})
        self.assertEqual(rows[SHOP_A]["account_hold_ops"], ["enable"])
        self.assertEqual(rows[SHOP_B]["account_hold_ops"], ["disable"])
        section = edit["account_hold"]
        self.assertEqual((section["scope"], section["ops"], section["hold"]["status"]), ("platform", ["enable"], "held"))
        self.assertFalse(edit["profile"]["is_active"])


class HoldNoticeTests(HoldHarness):
    async def test_customer_hears_once_when_disabled_and_once_when_enabled(self) -> None:
        await self._disable_customer(OWNER)
        await self._run_all()
        await self._enable_customer(OWNER)
        await self._run_all()
        self.assertEqual(
            [(n["user"], n["event"], n["shop_id"]) for n in self.notices],
            [(CUSTOMER, "account_hold", None), (CUSTOMER, "account_release", None)],
        )
        self.assertEqual(self.notices[0]["reason"], REASON)
        self.assertIsNone(self.notices[1]["reason"])

    async def test_shop_notice_comes_from_that_shops_bot(self) -> None:
        await self._disable_customer(shop_staff(SHOP_A))
        self.assertEqual([(n["event"], n["shop_id"]) for n in self.notices], [("account_hold", SHOP_A)])

    async def test_refused_disable_sends_nothing(self) -> None:
        with self.assertRaises((PermissionError, ValueError)):
            async with self.Session() as session:
                await disable_customer(session, shop_staff(SHOP_B), CUSTOMER, REASON)
        self.assertEqual(self.notices, [])

    async def test_shop_owner_hears_from_the_platform_bot(self) -> None:
        await self._disable_shop(OWNER, SHOP_A)
        await self._enable_shop(OWNER, SHOP_A)
        self.assertEqual([(n["user"], n["event"], n["shop_id"]) for n in self.notices],
                         [(SHOP_A, "shop_hold", None), (SHOP_A, "shop_release", None)])


class HoldNoticeTextTests(unittest.TestCase):
    def test_reason_and_name_are_escaped_for_telegram_html(self) -> None:
        from app.services.notifications import format_account_edit_admin, format_account_edit_subject

        text = format_account_edit_subject(event="account_hold", reason="<b>x</b>")
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", text)
        self.assertIn("خاموش", text)
        user = SimpleNamespace(full_name="<i>evil</i>", username=None, telegram_id=5, role="user")
        admin = format_account_edit_admin(event="shop_hold", user=user, reason="r", actor="<a>")
        self.assertNotIn("<i>evil", admin)
        self.assertNotIn("<a>", admin)


class HoldBotTests(HoldHarness):
    """The bot buttons call the same service, with the acting scope taken from the bot."""

    def _callback(self, data: str):
        message = MagicMock(edit_text=AsyncMock(), answer=AsyncMock())
        return MagicMock(data=data, answer=AsyncMock(), message=message)

    def _message(self, text: str):
        return MagicMock(text=text, answer=AsyncMock())

    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        from aiogram.fsm.context import FSMContext
        from aiogram.fsm.storage.base import StorageKey
        from aiogram.fsm.storage.memory import MemoryStorage

        async with self.Session() as session:
            for shop in (SHOP_A, SHOP_B):
                profile = await session.scalar(select(ResellerProfile).where(ResellerProfile.user_id == shop))
                profile.web_permissions = profile.bot_permissions = "dashboard,accounts_disable"
            await session.commit()
        self.state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=1, user_id=1))
        self.shop_ctx = {"is_reseller_bot": True, "reseller_owner_id": SHOP_A}

    async def _shop_actor(self, session):
        return await session.get(BotUser, SHOP_A)

    async def test_shop_bot_disables_its_customer_after_a_reason_and_enables_again(self) -> None:
        from app.bot.handlers import account_hold_bot as bot

        async with self.Session() as session:
            actor = await self._shop_actor(session)
            await bot.ahb_ask_reason(self._callback(f"ahb:cd:{CUSTOMER}"), self.state, session, actor, **self.shop_ctx)
            reply = self._message(REASON)
            await bot.ahb_disable(reply, self.state, session, actor, **self.shop_ctx)
        self.assertIn("غیرفعال شد", reply.answer.await_args.args[0])
        await self._run_all()
        self.assertEqual(self.panel.status(501), "disabled")
        self.assertEqual(self.panel.status(503), "active")  # another shop's service

        async with self.Session() as session:
            show = self._callback(f"ahb:c:{CUSTOMER}")
            await bot.ahb_show(show, session, await self._shop_actor(session), **self.shop_ctx)
            markup = show.message.edit_text.await_args.kwargs["reply_markup"]
            self.assertIn(f"ahb:ce:{CUSTOMER}", [b.callback_data for row in markup.inline_keyboard for b in row])
            enable = self._callback(f"ahb:ce:{CUSTOMER}")
            await bot.ahb_enable(enable, session, await self._shop_actor(session), **self.shop_ctx)
        await self._run_all()
        self.assertEqual(self.panel.status(501), "active")

    async def test_another_shops_customer_and_forged_callbacks_are_refused(self) -> None:
        from app.bot.handlers import account_hold_bot as bot

        async with self.Session() as session:
            actor = await self._shop_actor(session)
            for data in (f"ahb:c:{OTHER}", "ahb:c:abc", "ahb:x:101", f"ahb:s:{SHOP_B}", f"ahb:s:{SHOP_A}"):
                callback = self._callback(data)
                await bot.ahb_show(callback, session, actor, **self.shop_ctx)
                self.assertTrue(callback.answer.await_args.kwargs.get("show_alert"), data)
            refused = self._callback(f"ahb:cd:{OTHER}")
            await bot.ahb_ask_reason(refused, self.state, session, actor, **self.shop_ctx)
            self.assertTrue(refused.answer.await_args.kwargs.get("show_alert"))
        self.assertEqual(await self._holds(), [])

    async def test_main_bot_needs_the_owner(self) -> None:
        from app.bot.handlers import account_hold_bot as bot

        async with self.Session() as session:
            stranger = await session.get(BotUser, OTHER)
            callback = self._callback(f"ahb:c:{CUSTOMER}")
            with patch.object(bot, "owner_bot_staff", return_value=None):
                await bot.ahb_show(callback, session, stranger, is_reseller_bot=False)
        self.assertTrue(callback.answer.await_args.kwargs.get("show_alert"))

    async def test_owner_on_the_main_bot_disables_a_shop(self) -> None:
        from app.bot.handlers import account_hold_bot as bot
        from app.services.platform_identity import bot_owner_staff

        async with self.Session() as session:
            owner = await session.get(BotUser, OTHER)
            with patch.object(bot, "owner_bot_staff", side_effect=lambda user, **_kw: bot_owner_staff(user)):
                await bot.ahb_ask_reason(self._callback(f"ahb:sd:{SHOP_B}"), self.state, session, owner,
                                         is_reseller_bot=False)
                done = self._message(SHOP_REASON)
                await bot.ahb_disable(done, self.state, session, owner, is_reseller_bot=False)
        self.assertIn("غیرفعال شد", done.answer.await_args.args[0])
        await self._run_all()
        self.assertFalse((await self._profile(SHOP_B)).is_active)
        self.assertEqual(self.panel.status(503), "disabled")

    async def test_card_buttons_fit_telegram_and_show_only_with_the_key(self) -> None:
        from app.bot import keyboards as kb
        from app.bot.handlers import reseller_customer_tools as tools

        async with self.Session() as session:
            actor = await self._shop_actor(session)
            profile = await session.scalar(select(ResellerProfile).where(ResellerProfile.user_id == SHOP_A))
            datas = [b.callback_data for row in tools.customer_tool_rows(profile, actor, CUSTOMER) for b in row]
            self.assertIn(f"ahb:c:{CUSTOMER}", datas)
            profile.web_permissions = profile.bot_permissions = "dashboard"
            self.assertEqual(tools.customer_tool_rows(profile, actor, CUSTOMER), [])
        owner_rows = kb.admin_user_actions(CUSTOMER, is_blocked=False, role="user").inline_keyboard
        admin_rows = kb.admin_user_actions(CUSTOMER, is_blocked=False, role="admin").inline_keyboard
        shop_rows = kb.admin_reseller_actions(SHOP_A).inline_keyboard
        for data in (f"ahb:c:{CUSTOMER}", f"ahb:s:{SHOP_A}"):
            self.assertIn(data, [b.callback_data for rows in (owner_rows, shop_rows) for row in rows for b in row])
        self.assertNotIn(f"ahb:c:{CUSTOMER}", [b.callback_data for row in admin_rows for b in row])
        self.assertLessEqual(len(f"ahb:se:{10**12 - 1}".encode()), 64)

    async def test_hostile_reason_is_escaped_on_the_bot_screen(self) -> None:
        from app.bot.handlers import account_hold_bot as bot

        view = HoldView("held", "<b>x</b>", "root", {"disabled": 2}, True)
        text = bot._panel_text(bot.KIND_CUSTOMER, HoldPanel(view, True))
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", text)
        self.assertNotIn("<b>x", text)


class AccountHoldMigrationTests(unittest.TestCase):
    def test_upgrade_twice_and_downgrade_keep_existing_rows(self) -> None:
        import importlib.util
        from pathlib import Path

        import sqlalchemy as sa
        from alembic.migration import MigrationContext
        from alembic.operations import Operations
        from sqlalchemy import text

        from tests.postgres_support import scoped_sync_engine

        path = Path(__file__).resolve().parents[1] / "alembic/versions/0152_account_holds.py"
        spec = importlib.util.spec_from_file_location("account_holds_migration", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        engine = scoped_sync_engine()
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE bot_users (id INTEGER PRIMARY KEY)"))
            conn.execute(text("CREATE TABLE user_services (id INTEGER PRIMARY KEY, pg_username TEXT)"))
            conn.execute(text("INSERT INTO bot_users VALUES (7)"))
            conn.execute(text("INSERT INTO user_services VALUES (1, 'old-service')"))
            with Operations.context(MigrationContext.configure(conn)):
                migration.upgrade()
                migration.upgrade()
                names = {ix["name"] for ix in sa.inspect(conn).get_indexes("account_holds")}
                self.assertIn("uq_account_holds_open", names)
                conn.execute(text("INSERT INTO account_holds (kind, target_user_id) VALUES ('customer', 7)"))
                with self.assertRaises(sa.exc.IntegrityError):
                    with conn.begin_nested():
                        conn.execute(text("INSERT INTO account_holds (kind, target_user_id) VALUES ('customer', 7)"))
                migration.downgrade()
                self.assertNotIn("account_holds", sa.inspect(conn).get_table_names())
                self.assertEqual(conn.execute(text("SELECT pg_username FROM user_services")).scalar(), "old-service")
                migration.upgrade()
        engine.dispose()


if __name__ == "__main__":
    unittest.main()
