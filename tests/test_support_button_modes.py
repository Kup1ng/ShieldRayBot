"""The bot's «پشتیبانی» button follows the shop's choice: tickets, or one direct chat link."""

from __future__ import annotations

import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bot.handlers import support as support_handlers
from app.bot.handlers.reply_nav import open_support_home, open_support_list, open_support_new
from app.bot.support_desk import open_direct_support, refuse_ticket_start
from app.db.models import Base, BotUser, Ticket
from app.services.miniapp_support_link import (
    MODE_SETTING,
    TICKETS_OFF,
    URL_SETTING,
    direct_support_url,
    save_support_choice,
)
from app.services.support_button import direct_support_button
from app.services.tickets_panel import support_button_payload
from app.services.users import (
    clear_settings_cache,
    get_all_settings,
    reset_shop_reseller_id,
    set_settings_bulk,
    set_shop_reseller_id,
)
from tests.pgtest import pg_engine

SHOP, OTHER_SHOP = 5, 6
PLATFORM_LINK, SHOP_LINK = "https://t.me/platform_help", "https://t.me/nova_support"
SHOP_NEW_CALLBACK = "nv:s:new"


@contextmanager
def in_bot(shop_id: int | None):
    """Run as the bot of one shop (``None`` = the platform bot), the way the bot middleware does."""
    token = set_shop_reseller_id(shop_id)
    try:
        yield
    finally:
        reset_shop_reseller_id(token)


def buttons(markup) -> list:
    return [button for row in markup.inline_keyboard for button in row]


def fake_state(data: dict | None = None) -> MagicMock:
    state = MagicMock()
    state.get_data = AsyncMock(return_value=data or {})
    state.clear = AsyncMock()
    state.update_data = AsyncMock()
    return state


def customer(user_id: int, telegram_id: int) -> SimpleNamespace:
    return SimpleNamespace(id=user_id, telegram_id=telegram_id, full_name="x", username="x")


class SupportButtonBotTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        clear_settings_cache()
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.Session() as session:
            session.add_all([
                BotUser(id=SHOP, telegram_id=5005, referral_code="o5", role="reseller"),
                BotUser(id=OTHER_SHOP, telegram_id=6006, referral_code="o6", role="reseller"),
                BotUser(id=10, telegram_id=1010, referral_code="c10", role="user", reseller_id=SHOP),
                BotUser(id=11, telegram_id=1011, referral_code="c11", role="user"),
                BotUser(id=12, telegram_id=1012, referral_code="c12", role="user", reseller_id=OTHER_SHOP),
            ])
            await session.commit()
            await save_support_choice(session, shop_id=SHOP, mode="link", url="@nova_support")
        clear_settings_cache()
        self.panel = AsyncMock(return_value=None)
        self.patches = [
            patch("app.bot.support_desk.present_inline_only", self.panel),
            patch("app.bot.nav_inline.present_inline_only", self.panel),
        ]
        for started in self.patches:
            started.start()

    async def asyncTearDown(self) -> None:
        for started in self.patches:
            started.stop()
        clear_settings_cache()
        await self.engine.dispose()

    def shown(self):
        """The (text, markup) of the last panel the bot presented."""
        call = self.panel.await_args
        return call.kwargs["text"], call.kwargs["inline"]

    async def tickets(self) -> list[Ticket]:
        async with self.Session() as session:
            return list((await session.scalars(select(Ticket))).all())

    async def home(self, shop_id: int | None) -> list:
        self.panel.reset_mock()
        with in_bot(shop_id):
            async with self.Session() as session:
                await open_support_home(MagicMock(), session, SimpleNamespace(id=1), None, push=False)
        return buttons(self.shown()[1])

    # --- link mode: one tap to the support account ---

    async def test_link_mode_opens_one_url_button_to_the_normalized_link(self) -> None:
        found = await self.home(SHOP)
        self.assertEqual([b.url for b in found if b.url], [SHOP_LINK])
        self.assertEqual([b.text for b in found if b.url], ["💬 گفتگو با پشتیبانی"])
        self.assertNotIn(SHOP_NEW_CALLBACK, [b.callback_data for b in found])

    async def test_link_mode_replaces_the_ticket_buttons_on_the_legacy_support_callbacks_too(self) -> None:
        for handler in (support_handlers.support_home, support_handlers.support_tickets_home):
            with self.subTest(handler=handler.__name__):
                self.panel.reset_mock()
                callback = SimpleNamespace(answer=AsyncMock(), message=MagicMock())
                with in_bot(SHOP):
                    async with self.Session() as session:
                        await handler(callback, session)
                self.assertEqual([b.url for b in buttons(self.shown()[1]) if b.url], [SHOP_LINK])

    async def test_link_mode_refuses_starting_a_ticket_from_every_entry_point(self) -> None:
        with in_bot(SHOP):
            async with self.Session() as session:
                await open_support_new(MagicMock(), session, fake_state())
                text, markup = self.shown()
                self.assertIn(TICKETS_OFF, text)
                self.assertEqual([b.url for b in buttons(markup) if b.url], [SHOP_LINK])
                self.panel.reset_mock()
                callback = SimpleNamespace(answer=AsyncMock(), message=MagicMock())
                with patch("app.bot.nav_input.ask_text", AsyncMock()) as ask:
                    await support_handlers.support_new(callback, fake_state(), session)
                    ask.assert_not_awaited()
        self.assertIn(TICKETS_OFF, self.shown()[0])

    async def test_a_ticket_typed_after_the_switch_to_link_mode_is_not_stored(self) -> None:
        for handler, text in ((support_handlers.support_subject, "help"), (support_handlers.support_body, "my service is down")):
            with self.subTest(handler=handler.__name__):
                self.panel.reset_mock()
                state = fake_state({"subject": "help"})
                message = SimpleNamespace(text=text, answer=AsyncMock(), bot=MagicMock())
                with in_bot(SHOP):
                    async with self.Session() as session:
                        await handler(message, state, session, customer(10, 1010))
                state.clear.assert_awaited()
                self.assertIn(TICKETS_OFF, self.shown()[0])
        self.assertEqual(await self.tickets(), [])

    # --- ticket mode stays as it was ---

    async def test_ticket_mode_still_shows_the_ticket_buttons_and_no_chat_link(self) -> None:
        found = await self.home(OTHER_SHOP)
        self.assertIn(SHOP_NEW_CALLBACK, [b.callback_data for b in found])
        self.assertEqual([b for b in found if b.url], [])

    async def test_ticket_mode_still_starts_a_ticket_and_stores_it_for_its_own_shop(self) -> None:
        with in_bot(OTHER_SHOP):
            async with self.Session() as session:
                with patch("app.bot.nav_input.ask_text", AsyncMock()) as ask:
                    await open_support_new(MagicMock(), session, fake_state())
                    ask.assert_awaited_once()
                state = fake_state({"subject": "help"})
                message = SimpleNamespace(text="my service is down", answer=AsyncMock(), bot=MagicMock())
                with patch("app.services.notifications.notify_new_ticket", AsyncMock(return_value=1)), patch(
                    "app.bot.menu_nav.restore_main_reply", AsyncMock()
                ):
                    await support_handlers.support_body(
                        message, state, session, customer(12, 1012), is_reseller_bot=True, reseller_owner_id=OTHER_SHOP
                    )
        [ticket] = await self.tickets()
        self.assertEqual((ticket.user_id, ticket.reseller_id), (12, OTHER_SHOP))

    async def test_existing_tickets_stay_listed_in_link_mode(self) -> None:
        async with self.Session() as session:
            session.add(Ticket(user_id=10, reseller_id=SHOP, subject="old question", status="answered"))
            await session.commit()
        with in_bot(SHOP):
            async with self.Session() as session:
                await open_support_list(MagicMock(), session, SimpleNamespace(id=10))
        self.assertIn("support:view:", " ".join(str(b.callback_data) for b in buttons(self.shown()[1])))

    # --- every shop reads only its own choice ---

    async def test_each_bot_follows_its_own_choice_only(self) -> None:
        async with self.Session() as session:
            await save_support_choice(session, shop_id=None, mode="link", url=PLATFORM_LINK)
        clear_settings_cache()
        self.assertEqual([b.url for b in await self.home(None) if b.url], [PLATFORM_LINK])
        self.assertEqual([b.url for b in await self.home(SHOP) if b.url], [SHOP_LINK])
        self.assertEqual([b.url for b in await self.home(OTHER_SHOP) if b.url], [])

    async def test_a_shop_in_link_mode_does_not_close_the_platform_ticket_desk(self) -> None:
        with in_bot(None):
            async with self.Session() as session:
                self.assertFalse(await refuse_ticket_start(MagicMock(), await get_all_settings(session)))
        self.panel.assert_not_awaited()

    async def test_a_shop_in_ticket_mode_does_not_follow_the_platform_link(self) -> None:
        async with self.Session() as session:
            await save_support_choice(session, shop_id=None, mode="link", url=PLATFORM_LINK)
        clear_settings_cache()
        with in_bot(OTHER_SHOP):
            async with self.Session() as session:
                ui = await get_all_settings(session)
        self.assertEqual(direct_support_url(ui), "")
        self.assertFalse(await open_direct_support(MagicMock(), ui))

    # --- only a clean link reaches a button ---

    async def test_a_hand_edited_hostile_row_never_becomes_a_button(self) -> None:
        for url in ("javascript:alert(1)", "http://example.com", "tg://user?id=1", ""):
            with self.subTest(url=url):
                async with self.Session() as session:
                    await set_settings_bulk(session, {MODE_SETTING: "link", URL_SETTING: url}, reseller_id=OTHER_SHOP)
                clear_settings_cache()
                found = await self.home(OTHER_SHOP)
                self.assertEqual([b for b in found if b.url], [])
                self.assertIn(SHOP_NEW_CALLBACK, [b.callback_data for b in found])

    def test_the_button_builder_refuses_what_is_not_a_clean_link(self) -> None:
        for url in ("javascript:alert(1)", "http://example.com", "", "data:text/html,x"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                direct_support_button(url)
        self.assertEqual(direct_support_button("@nova_support").url, SHOP_LINK)


class SupportButtonPanelTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        clear_settings_cache()
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.Session() as session:
            session.add_all([
                BotUser(id=SHOP, telegram_id=5005, referral_code="o5", role="reseller"),
                BotUser(id=OTHER_SHOP, telegram_id=6006, referral_code="o6", role="reseller"),
            ])
            await session.commit()
            await save_support_choice(session, shop_id=None, mode="link", url=PLATFORM_LINK)
            await save_support_choice(session, shop_id=SHOP, mode="link", url=SHOP_LINK)
        clear_settings_cache()

    async def asyncTearDown(self) -> None:
        clear_settings_cache()
        await self.engine.dispose()

    async def payload(self, staff: dict) -> dict | None:
        async with self.Session() as session:
            return await support_button_payload(session, staff)

    async def test_the_owner_sees_and_saves_the_platform_choice(self) -> None:
        payload = await self.payload({"role": "admin", "web_owner": True})
        self.assertEqual((payload["support_mode"], payload["support_url"]), ("link", PLATFORM_LINK))
        self.assertEqual(payload["save_action"], "/settings/miniapp-support")

    async def test_a_shop_sees_only_its_own_choice_and_saves_to_its_own_endpoint(self) -> None:
        mine = await self.payload({"role": "reseller", "bot_user_id": SHOP, "permissions": ["shop_settings"]})
        other = await self.payload({"role": "reseller", "bot_user_id": OTHER_SHOP, "permissions": ["shop_settings"]})
        self.assertEqual((mine["support_mode"], mine["support_url"]), ("link", SHOP_LINK))
        self.assertEqual((other["support_mode"], other["support_url"]), ("ticket", ""))
        self.assertEqual(mine["save_action"], "/shop-settings/miniapp-support")

    async def test_staff_without_the_shop_settings_permission_get_no_card(self) -> None:
        self.assertIsNone(await self.payload({"role": "reseller", "bot_user_id": SHOP, "permissions": ["orders", "tickets"]}))

    async def test_staff_without_a_shop_never_see_the_platform_choice(self) -> None:
        self.assertIsNone(await self.payload({"role": "reseller", "bot_user_id": 0, "permissions": ["shop_settings"]}))

    async def test_a_bare_admin_session_is_not_the_owner_and_gets_no_card(self) -> None:
        self.assertIsNone(await self.payload({"role": "admin"}))
