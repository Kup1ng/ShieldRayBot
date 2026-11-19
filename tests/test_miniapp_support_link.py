"""The Mini App support button: a ticket screen or a chat link, chosen per shop in the settings."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import urlencode

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.miniapp_brand_pages import register_miniapp_brand_pages
from app.api.miniapp_pages import register_miniapp_pages
from app.api.miniapp_support import register_miniapp_support
from app.db.models import Base, BotUser, ResellerProfile, Ticket
from app.services.authz import authz_from_staff, can_shop
from app.services.miniapp_shop import PLATFORM_SWITCH, SHOP_SWITCH, new_shop_key
from app.services.miniapp_support_link import (
    MODE_SETTING,
    URL_MAX,
    URL_SETTING,
    normalize_support_choice,
    normalize_support_url,
    save_support_choice,
    support_extra,
    support_payload,
)
from app.services.secret_box import seal_bot_token
from app.services.users import clear_settings_cache, get_all_settings, set_settings_bulk
from tests.pgtest import pg_engine

MAIN_TOKEN = "111111:main-bot-token"
SHOP_TOKEN = "222222:shop-bot-token"
OTHER_SHOP_TOKEN = "333333:other-shop-token"
SHOP, OTHER_SHOP = 5, 6
KEY, OTHER_KEY = new_shop_key(), new_shop_key()
PERMS = '["orders","payments","miniapp","shop_settings"]'
PLATFORM_CUSTOMER, CUSTOMER, OTHER_CUSTOMER = 1011, 1010, 1012
PLATFORM_LINK, SHOP_LINK = "https://t.me/platform_help", "https://t.me/nova_support"


def signed(token: str, telegram_id: int) -> str:
    fields = {"auth_date": str(int(time.time())), "user": json.dumps({"id": telegram_id}, separators=(",", ":"))}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


class NormalizeSupportUrlTests(unittest.TestCase):
    def test_telegram_forms_become_one_t_me_link(self) -> None:
        cases = {
            "@some_support": "https://t.me/some_support",
            "  @Some_Support  ": "https://t.me/Some_Support",
            "t.me/some_support": "https://t.me/some_support",
            "T.me/some_support": "https://t.me/some_support",
            "https://t.me/some_support": "https://t.me/some_support",
            "https://t.me/some_support/": "https://t.me/some_support",
            "HTTPS://T.ME/some_support": "https://t.me/some_support",
            "https://telegram.me/some_support": "https://t.me/some_support",
            "tg://resolve?domain=some_support": "https://t.me/some_support",
            "https://t.me/help_bot?start=vip-1": "https://t.me/help_bot?start=vip-1",
            "tg://resolve?domain=help_bot&start=vip": "https://t.me/help_bot?start=vip",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(normalize_support_url(raw), expected)

    def test_other_https_addresses_are_kept_clean(self) -> None:
        self.assertEqual(normalize_support_url("https://wa.me/989121234567"), "https://wa.me/989121234567")
        self.assertEqual(normalize_support_url("https://Example.COM/help?a=1&b=2"), "https://example.com/help?a=1&b=2")
        self.assertEqual(normalize_support_url("https://example.com:443/x"), "https://example.com/x")

    def test_empty_stays_empty(self) -> None:
        for raw in ("", "   ", None):
            self.assertEqual(normalize_support_url(raw), "")

    def test_hostile_and_malformed_values_are_refused(self) -> None:
        bad = [
            "javascript:alert(1)", "JaVaScRiPt:alert(1)", "data:text/html,<script>alert(1)</script>",
            "http://example.com/help", "http://t.me/some_support", "ftp://example.com/x", "file:///etc/passwd",
            "//example.com/help", "example.com/help", "some_support", "@", "@abc", "@1abcde", "@bad-name_here",
            "@name with space", "https://t.me/", "https://t.me/ab", "https://t.me/a b c d e",
            "https://t.me/some_support/extra", "https://t.me/some_support?x=1", "https://t.me/+InviteHash123",
            "https://t.me/some_support?start=a b", "https://t.me/help_bot?start=" + "x" * 65,
            "https://t.me/some_support#frag", "https://t.me:8443/some_support",
            "https://user:pass@example.com/x", "https://t.me@evil.example/some_support",
            "https://exa mple.com", "https://example.com/a b", "https://example.com/\nfoo", "https://example.com/\x00",
            "https://localhost/x", "https://example/x", "https://-bad.example.com", "https://example.com:99999/x",
            "https://example.com:abc/x", "https://[::1]/x", "https://example.com#frag",
            "tg://user?id=123456", "tg://resolve", "tg://resolve?domain=ab", "tg://resolve?domain=some_support&x=1",
            "tg://msg?text=hi", "tg://resolve/extra?domain=some_support", "tg://resolve?domain=a&domain=b",
            "mailto:a@b.co", "vbscript:x", "‮https://t.me/some_support",
        ]
        for raw in bad:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                normalize_support_url(raw)

    def test_over_long_values_are_refused(self) -> None:
        with self.assertRaises(ValueError):
            normalize_support_url("https://example.com/" + "a" * URL_MAX)
        self.assertEqual(len(normalize_support_url("https://example.com/" + "a" * (URL_MAX - 20))), URL_MAX)

    def test_error_text_is_persian(self) -> None:
        with self.assertRaises(ValueError) as caught:
            normalize_support_url("javascript:alert(1)")
        self.assertRegex(str(caught.exception), r"[؀-ۿ]")
        self.assertNotIn("javascript", str(caught.exception))


class SupportChoiceTests(unittest.TestCase):
    def test_link_mode_needs_a_valid_link(self) -> None:
        self.assertEqual(normalize_support_choice("link", "@some_support"), ("link", "https://t.me/some_support"))
        for url in ("", "  ", None, "javascript:1", "http://example.com"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                normalize_support_choice("link", url)

    def test_ticket_mode_is_the_default_and_keeps_only_a_valid_link(self) -> None:
        self.assertEqual(normalize_support_choice(None, None), ("ticket", ""))
        self.assertEqual(normalize_support_choice("", ""), ("ticket", ""))
        self.assertEqual(normalize_support_choice("ticket", "@some_support"), ("ticket", "https://t.me/some_support"))
        self.assertEqual(normalize_support_choice("ticket", "javascript:1"), ("ticket", ""))

    def test_unknown_modes_are_refused(self) -> None:
        for mode in ("chat", "LINKS", "1", "<b>", "ticket;link"):
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                normalize_support_choice(mode, "@some_support")

    def test_mode_is_case_and_space_tolerant(self) -> None:
        self.assertEqual(normalize_support_choice(" LINK ", "@some_support")[0], "link")

    def test_payload_defaults_to_ticket_and_hides_the_link_outside_link_mode(self) -> None:
        self.assertEqual(support_payload({}), {"support_mode": "ticket", "support_url": ""})
        self.assertEqual(
            support_payload({MODE_SETTING: "ticket", URL_SETTING: "https://t.me/some_support"}),
            {"support_mode": "ticket", "support_url": ""},
        )
        self.assertEqual(
            support_payload({MODE_SETTING: "link", URL_SETTING: "https://t.me/some_support"}),
            {"support_mode": "link", "support_url": "https://t.me/some_support"},
        )

    def test_a_hand_edited_bad_row_never_reaches_the_mini_app(self) -> None:
        for url in ("javascript:alert(1)", "", "http://example.com", "https://t.me/x"):
            with self.subTest(url=url):
                self.assertEqual(
                    support_payload({MODE_SETTING: "link", URL_SETTING: url}),
                    {"support_mode": "ticket", "support_url": ""},
                )
        self.assertEqual(support_payload({MODE_SETTING: "<script>", URL_SETTING: "@some_support"})["support_mode"], "ticket")

    def test_the_panel_form_keeps_a_saved_link_while_in_ticket_mode(self) -> None:
        extra = support_extra({MODE_SETTING: "ticket", URL_SETTING: "https://t.me/some_support"})
        self.assertEqual(extra, {"support_mode": "ticket", "support_url": "https://t.me/some_support", "support_url_max": URL_MAX})


async def _require_shop_settings_for(staff: dict) -> dict:
    """The same gate as ``require_perm("shop_settings")``, without a session."""
    if not can_shop(authz_from_staff(staff), "shop_settings"):
        raise HTTPException(403, "forbidden")
    return staff


class SupportScopeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        clear_settings_cache()
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        now = datetime.now(timezone.utc)
        async with self.Session() as session:
            session.add_all([
                BotUser(id=SHOP, telegram_id=5005, referral_code="o5", role="reseller"),
                BotUser(id=OTHER_SHOP, telegram_id=6006, referral_code="o6", role="reseller"),
                BotUser(id=10, telegram_id=CUSTOMER, referral_code="c10", role="user", reseller_id=SHOP),
                BotUser(id=11, telegram_id=PLATFORM_CUSTOMER, referral_code="c11", role="user"),
                BotUser(id=12, telegram_id=OTHER_CUSTOMER, referral_code="c12", role="user", reseller_id=OTHER_SHOP),
                ResellerProfile(id=1, user_id=SHOP, is_active=True, setup_completed_at=now,
                                bot_token=seal_bot_token(SHOP_TOKEN), miniapp_key=KEY, web_permissions=PERMS),
                ResellerProfile(id=2, user_id=OTHER_SHOP, is_active=True, setup_completed_at=now,
                                bot_token=seal_bot_token(OTHER_SHOP_TOKEN), miniapp_key=OTHER_KEY,
                                web_permissions=PERMS, bot_username="other_shop_bot"),
            ])
            await session.commit()
            await set_settings_bulk(session, {PLATFORM_SWITCH: "1", MODE_SETTING: "link", URL_SETTING: PLATFORM_LINK})
            await set_settings_bulk(session, {SHOP_SWITCH: "1", MODE_SETTING: "link", URL_SETTING: SHOP_LINK}, reseller_id=SHOP)
            await set_settings_bulk(session, {SHOP_SWITCH: "1"}, reseller_id=OTHER_SHOP)
        clear_settings_cache()
        settings = SimpleNamespace(miniapp_enabled=True, bot_token=MAIN_TOKEN, currency="تومان")
        self.patches = [
            patch("app.services.miniapp_auth.get_settings", return_value=settings),
            patch("app.services.miniapp_auth.assert_mini_force_join", return_value=None),
        ]
        for p in self.patches:
            p.start()

        async def get_db():
            async with self.Session() as session:
                yield session

        self.staff: dict = {}

        async def current_staff() -> dict:
            return self.staff

        async def shop_settings_staff() -> dict:
            return await _require_shop_settings_for(self.staff)

        app = FastAPI()
        register_miniapp_pages(app, render=lambda *_a, **_k: HTMLResponse("page"), get_db=get_db)
        register_miniapp_brand_pages(app, require_admin=current_staff, require_shop_settings=shop_settings_staff, get_db=get_db)
        register_miniapp_support(app, get_db=get_db)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        for p in reversed(self.patches):
            p.stop()
        clear_settings_cache()
        await self.engine.dispose()

    async def customer(self, token: str, telegram_id: int, key: str | None = None) -> dict:
        headers = {"X-Telegram-Init-Data": signed(token, telegram_id)}
        if key:
            headers["X-Mini-Shop"] = key
        response = await self.client.get("/api/mini/me", headers=headers)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["customer"]

    async def settings(self, shop_id: int | None) -> dict[str, str]:
        clear_settings_cache()
        async with self.Session() as session:
            return await get_all_settings(session, reseller_id=shop_id)

    async def saved_pair(self, shop_id: int | None) -> tuple[str, str]:
        values = await self.settings(shop_id)
        return values.get(MODE_SETTING, ""), values.get(URL_SETTING, "")

    # --- what the Mini App is told ---

    async def test_each_mini_app_gets_only_its_own_support_choice(self) -> None:
        platform = await self.customer(MAIN_TOKEN, PLATFORM_CUSTOMER)
        self.assertEqual((platform["support_mode"], platform["support_url"]), ("link", PLATFORM_LINK))
        shop = await self.customer(SHOP_TOKEN, CUSTOMER, KEY)
        self.assertEqual((shop["support_mode"], shop["support_url"]), ("link", SHOP_LINK))

    async def test_a_shop_that_never_chose_stays_on_tickets_and_never_inherits_another_choice(self) -> None:
        other = await self.customer(OTHER_SHOP_TOKEN, OTHER_CUSTOMER, OTHER_KEY)
        self.assertEqual((other["support_mode"], other["support_url"]), ("ticket", ""))

    # --- link mode replaces tickets ---

    def headers(self, token: str, telegram_id: int, key: str | None = None) -> dict[str, str]:
        out = {"X-Telegram-Init-Data": signed(token, telegram_id)}
        if key:
            out["X-Mini-Shop"] = key
        return out

    async def tickets(self) -> list[Ticket]:
        async with self.Session() as session:
            return list((await session.scalars(select(Ticket))).all())

    async def answered_ticket(self, user_id: int, shop_id: int) -> None:
        async with self.Session() as session:
            session.add(Ticket(user_id=user_id, reseller_id=shop_id, subject="s", status="answered"))
            await session.commit()

    async def test_a_desk_in_link_mode_refuses_a_new_ticket_and_stores_none(self) -> None:
        body = {"subject": "help", "body": "my service is down"}
        response = await self.client.post("/api/mini/support/tickets", json=body, headers=self.headers(SHOP_TOKEN, CUSTOMER, KEY))
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("Traceback", response.text)
        self.assertEqual(await self.tickets(), [])

    async def test_a_desk_in_ticket_mode_still_takes_tickets_for_its_own_shop(self) -> None:
        body = {"subject": "help", "body": "my service is down"}
        with patch("app.api.miniapp_support._alert_staff", AsyncMock()):
            response = await self.client.post(
                "/api/mini/support/tickets", json=body, headers=self.headers(OTHER_SHOP_TOKEN, OTHER_CUSTOMER, OTHER_KEY)
            )
        self.assertEqual(response.status_code, 200, response.text)
        [ticket] = await self.tickets()
        self.assertEqual((ticket.user_id, ticket.reseller_id), (12, OTHER_SHOP))

    async def test_link_mode_shows_no_support_badge_and_ticket_mode_brings_it_back(self) -> None:
        await self.answered_ticket(10, SHOP)
        self.assertEqual((await self.customer(SHOP_TOKEN, CUSTOMER, KEY))["badges"]["support"], 0)
        async with self.Session() as session:
            await save_support_choice(session, shop_id=SHOP, mode="ticket", url="")
        clear_settings_cache()
        self.assertEqual((await self.customer(SHOP_TOKEN, CUSTOMER, KEY))["badges"]["support"], 1)

    async def test_ticket_mode_sends_no_link(self) -> None:
        async with self.Session() as session:
            await save_support_choice(session, shop_id=SHOP, mode="ticket", url="@kept_for_later")
        shop = await self.customer(SHOP_TOKEN, CUSTOMER, KEY)
        self.assertEqual((shop["support_mode"], shop["support_url"]), ("ticket", ""))
        self.assertEqual(await self.saved_pair(SHOP), ("ticket", "https://t.me/kept_for_later"))

    async def test_a_bad_stored_row_is_served_as_ticket_mode(self) -> None:
        async with self.Session() as session:
            await set_settings_bulk(session, {MODE_SETTING: "link", URL_SETTING: "javascript:alert(1)"}, reseller_id=SHOP)
        shop = await self.customer(SHOP_TOKEN, CUSTOMER, KEY)
        self.assertEqual((shop["support_mode"], shop["support_url"]), ("ticket", ""))

    # --- who can change it ---

    async def test_a_shop_owner_changes_only_their_own_shop(self) -> None:
        self.staff = {"role": "reseller", "bot_user_id": OTHER_SHOP, "permissions": ["shop_settings"]}
        response = await self.client.post("/shop-settings/miniapp-support", data={
            MODE_SETTING: "link", URL_SETTING: "@other_help", "reseller_id": str(SHOP), "shop_id": str(SHOP),
        })
        self.assertEqual(response.status_code, 303)
        self.assertIn("saved=1", response.headers["location"])
        self.assertEqual(await self.saved_pair(OTHER_SHOP), ("link", "https://t.me/other_help"))
        self.assertEqual(await self.saved_pair(SHOP), ("link", SHOP_LINK))
        self.assertEqual(await self.saved_pair(None), ("link", PLATFORM_LINK))

    async def test_staff_without_the_shop_settings_permission_cannot_change_the_support_button(self) -> None:
        self.staff = {"role": "reseller", "bot_user_id": SHOP, "permissions": ["orders", "payments"]}
        response = await self.client.post("/shop-settings/miniapp-support", data={MODE_SETTING: "ticket", URL_SETTING: ""})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(await self.saved_pair(SHOP), ("link", SHOP_LINK))

    async def test_staff_without_a_shop_cannot_save_a_shop_choice(self) -> None:
        for staff in ({"role": "admin"}, {"role": "reseller", "bot_user_id": 0, "permissions": ["shop_settings"]}):
            with self.subTest(staff=staff):
                self.staff = staff
                response = await self.client.post("/shop-settings/miniapp-support", data={MODE_SETTING: "ticket"})
                self.assertEqual(response.status_code, 303)
                self.assertNotIn("saved=1", response.headers["location"])
        self.assertEqual(await self.saved_pair(None), ("link", PLATFORM_LINK))
        self.assertEqual(await self.saved_pair(SHOP), ("link", SHOP_LINK))

    async def test_the_platform_form_saves_platform_settings_only(self) -> None:
        self.staff = {"role": "admin"}
        response = await self.client.post("/settings/miniapp-support", data={MODE_SETTING: "link", URL_SETTING: "t.me/main_help"})
        self.assertIn("saved=1", response.headers["location"])
        self.assertEqual(await self.saved_pair(None), ("link", "https://t.me/main_help"))
        self.assertEqual(await self.saved_pair(SHOP), ("link", SHOP_LINK))

    async def test_link_mode_without_a_valid_link_is_refused_and_nothing_changes(self) -> None:
        self.staff = {"role": "reseller", "bot_user_id": SHOP, "permissions": ["shop_settings"]}
        for data in (
            {MODE_SETTING: "link", URL_SETTING: ""},
            {MODE_SETTING: "link", URL_SETTING: "javascript:alert(1)"},
            {MODE_SETTING: "link", URL_SETTING: "http://example.com"},
            {MODE_SETTING: "link", URL_SETTING: "x" * (URL_MAX + 1)},
            {MODE_SETTING: "bogus", URL_SETTING: "@some_support"},
        ):
            with self.subTest(data=data):
                response = await self.client.post("/shop-settings/miniapp-support", data=data)
                self.assertEqual(response.status_code, 303)
                location = response.headers["location"]
                self.assertIn("err=", location)
        self.assertEqual(await self.saved_pair(SHOP), ("link", SHOP_LINK))

    async def test_save_rejects_bad_values_at_the_service(self) -> None:
        async with self.Session() as session:
            with self.assertRaises(ValueError):
                await save_support_choice(session, shop_id=SHOP, mode="link", url="javascript:1")
        self.assertEqual(await self.saved_pair(SHOP), ("link", SHOP_LINK))


if __name__ == "__main__":
    unittest.main()
