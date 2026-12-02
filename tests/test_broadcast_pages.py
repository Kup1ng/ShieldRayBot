"""Group-message pages: the owner's and a shop's page data from one module, the live audience count, and sending
with a segment. A shop only ever counts, sends to and sees its own customers and plans."""

from __future__ import annotations

import unittest

import httpx
from fastapi import FastAPI
from sqlalchemy import select

from app.api.broadcast_queue_pages import register_platform_broadcast_pages
from app.api.shop_broadcast_pages import register_shop_broadcast_pages
from app.db.models import BroadcastLog
from tests.test_broadcast_audience import OTHER_SHOP, OTHER_SHOP_PLAN, SHOP, SHOP_PLAN, AudienceCase

OWNER = {"role": "admin", "permissions": [], "web_owner": True}
SHOP_STAFF = {"role": "reseller", "permissions": ["broadcast"], "bot_user_id": SHOP}
NO_PERMISSION = {"role": "reseller", "permissions": ["catalog_discounts"], "bot_user_id": SHOP}
CAMPAIGNS_ONLY = {"role": "reseller", "permissions": ["campaigns"], "bot_user_id": SHOP}


class PageCase(AudienceCase):
    def app(self, staff: dict, *, platform: bool = False) -> FastAPI:
        app = FastAPI()

        async def db():
            yield self.session

        async def guard():
            return staff

        if platform:
            register_platform_broadcast_pages(app, require_admin=guard, get_db=db)
        else:
            register_shop_broadcast_pages(app, require_staff=guard, get_db=db)
        return app

    async def call(self, staff: dict, method: str, url: str, *, platform: bool = False, **kw) -> httpx.Response:
        transport = httpx.ASGITransport(app=self.app(staff, platform=platform))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, url, follow_redirects=False, **kw)


class AudienceCountTests(PageCase):
    async def test_a_shop_counts_only_its_own_customers(self) -> None:
        response = await self.call(SHOP_STAFF, "GET", "/shop-broadcast/audience?segment=all")
        self.assertEqual(response.json()["count"], 2)
        response = await self.call(SHOP_STAFF, "GET", "/shop-broadcast/audience?segment=active")
        self.assertEqual((response.json()["count"], response.json()["label"]), (1, "سرویس فعال"))

    async def test_another_shops_plan_or_a_platform_segment_is_a_safe_400(self) -> None:
        for query in (f"segment=active&plan_id={OTHER_SHOP_PLAN}", "segment=admins", "segment=all&notice=1", "segment=expiring&days=-1"):
            with self.subTest(query=query):
                response = await self.call(SHOP_STAFF, "GET", f"/shop-broadcast/audience?{query}")
                self.assertEqual(response.status_code, 400)
                self.assertNotIn("Traceback", response.text)
                self.assertNotIn("<b>", response.text)

    async def test_the_owner_counts_platform_segments(self) -> None:
        response = await self.call(OWNER, "GET", "/broadcast/audience?segment=expiring&days=3", platform=True)
        self.assertEqual(response.json()["count"], 1)

    async def test_staff_without_the_permission_cannot_count(self) -> None:
        response = await self.call(NO_PERMISSION, "GET", "/shop-broadcast/audience?segment=all")
        self.assertEqual(response.status_code, 403)

    async def test_the_campaigns_permission_alone_does_not_open_group_messages(self) -> None:
        for method, path in (("GET", "/api/panel/shop-broadcast"), ("GET", "/shop-broadcast/audience?segment=all"),
                             ("POST", "/shop-broadcast/history/clear")):
            with self.subTest(path=path):
                response = await self.call(CAMPAIGNS_ONLY, method, path)
                self.assertEqual(response.status_code, 403)
        data = (await self.call(SHOP_STAFF, "GET", "/api/panel/shop-broadcast")).json()
        self.assertEqual(data["campaigns_href"], "")


class SendTests(PageCase):
    async def test_a_shop_message_is_queued_once_for_its_segment(self) -> None:
        form = {"segment": "never_bought", "text": "سلام", "request_token": "a" * 32,
                "btn_target": "shop", "btn_label": "", "btn_url": "", "btn_style": "", "btn_plan": ""}
        first = await self.call(SHOP_STAFF, "POST", "/shop-broadcast", data=form)
        again = await self.call(SHOP_STAFF, "POST", "/shop-broadcast", data=form)
        self.assertIn("ok=", first.headers["location"])
        self.assertIn("ok=", again.headers["location"])
        rows = list(await self.session.scalars(select(BroadcastLog)))
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0].shop_id, rows[0].audience, rows[0].total), (SHOP, "never_bought", 1))
        self.assertIn('"t": "shop"', rows[0].buttons)

    async def test_a_plan_button_outside_the_shops_scope_is_refused_and_nothing_is_queued(self) -> None:
        form = {"segment": "all", "text": "x", "request_token": "b" * 32, "btn_target": "plan",
                "btn_label": "", "btn_url": "", "btn_style": "", "btn_plan": str(OTHER_SHOP_PLAN)}
        response = await self.call(SHOP_STAFF, "POST", "/shop-broadcast", data=form)
        self.assertIn("err=", response.headers["location"])
        self.assertEqual(list(await self.session.scalars(select(BroadcastLog))), [])

    async def test_the_forward_switch_queues_a_shareable_message_and_the_history_says_so(self) -> None:
        form = {"segment": "all", "text": "سلام", "request_token": "d" * 32, "share_buttons": "1",
                "btn_target": "shop", "btn_label": "", "btn_url": "", "btn_style": "", "btn_plan": ""}
        response = await self.call(SHOP_STAFF, "POST", "/shop-broadcast", data=form)
        self.assertIn("ok=", response.headers["location"])
        row = await self.session.scalar(select(BroadcastLog))
        self.assertTrue(row.share_buttons)
        history = (await self.call(SHOP_STAFF, "GET", "/api/panel/shop-broadcast")).json()["history"]
        self.assertTrue(history[0]["share_buttons"])

    async def test_without_the_switch_buttons_stay_bot_buttons(self) -> None:
        form = {"segment": "all", "text": "سلام", "request_token": "e" * 32,
                "btn_target": "shop", "btn_label": "", "btn_url": "", "btn_style": "", "btn_plan": ""}
        await self.call(SHOP_STAFF, "POST", "/shop-broadcast", data=form)
        self.assertFalse((await self.session.scalar(select(BroadcastLog))).share_buttons)

    async def test_a_shop_may_send_a_button_for_a_plan_it_sells(self) -> None:
        form = {"segment": "active", "text": "x", "request_token": "c" * 32, "btn_target": "plan",
                "btn_label": "", "btn_url": "", "btn_style": "", "btn_plan": str(SHOP_PLAN)}
        response = await self.call(SHOP_STAFF, "POST", "/shop-broadcast", data=form)
        self.assertIn("ok=", response.headers["location"])
        row = await self.session.scalar(select(BroadcastLog))
        self.assertIn(f'"t": "{SHOP_PLAN}"', row.buttons)


class PageDataTests(PageCase):
    async def data(self, staff: dict, *, platform: bool) -> dict:
        url = "/api/panel/broadcast" if platform else "/api/panel/shop-broadcast"
        response = await self.call(staff, "GET", url, platform=platform)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        return response.json()

    @staticmethod
    def segment_keys(data: dict) -> set[str]:
        return {s["key"] for group in data["segment_groups"] for s in group["segments"]}

    async def test_the_shop_page_offers_only_shop_segments_and_plans(self) -> None:
        data = await self.data(SHOP_STAFF, platform=False)
        self.assertEqual(data["page_path"], "/shop-broadcast")
        self.assertFalse(data["is_platform"])
        self.assertIn("expiring", self.segment_keys(data))
        self.assertFalse({"admins", "resellers"} & self.segment_keys(data))
        self.assertFalse(data["notice_allowed"])
        self.assertEqual([p["name"] for p in data["audience_plans"]], ["پلن فروشگاه"])
        self.assertEqual([p["name"] for p in data["button_plans"]], ["پلن فروشگاه"])
        self.assertIsNotNone(data["recipient_limit"])
        self.assertRegex(data["request_token"], r"^[0-9a-f]{32}$")

    async def test_the_owner_page_has_staff_segments_and_the_notice_switch(self) -> None:
        data = await self.data(OWNER, platform=True)
        self.assertTrue({"admins", "resellers"} <= self.segment_keys(data))
        self.assertTrue(data["notice_allowed"])
        self.assertIsNone(data["recipient_limit"])
        self.assertIn("link", [t["value"] for g in data["button_target_groups"] for t in g["targets"]])

    async def test_history_shows_the_saved_audience_summary_as_plain_data_and_only_its_own(self) -> None:
        self.session.add(BroadcastLog(shop_id=SHOP, audience="active", text="<script>x</script>", total=1, status="done",
                                      audience_spec='{"segment": "active", "as_of": "2026-01-01T00:00:00+00:00", "label": "<i>سرویس</i>"}'))
        self.session.add(BroadcastLog(shop_id=OTHER_SHOP, audience="all", text="دیگری-پیام", total=1, status="done"))
        await self.session.commit()
        data = await self.data(SHOP_STAFF, platform=False)
        self.assertEqual([row["text_snippet"] for row in data["history"]], ["<script>x</script>"])
        self.assertEqual(data["history"][0]["audience_label"], "<i>سرویس</i>")

    async def test_the_channel_page_link_follows_the_staff_members_access(self) -> None:
        self.assertEqual((await self.data(OWNER, platform=True))["channels_href"], "/channels")
        self.assertEqual((await self.data(SHOP_STAFF, platform=False))["channels_href"], "")
        with_channels = {**SHOP_STAFF, "permissions": ["broadcast", "channel_posts"]}
        self.assertEqual((await self.data(with_channels, platform=False))["channels_href"], "/shop-channels")

    async def test_staff_without_the_permission_cannot_read_the_page_data(self) -> None:
        response = await self.call(NO_PERMISSION, "GET", "/api/panel/shop-broadcast")
        self.assertEqual(response.status_code, 403)


class PlatformHistoryTests(PageCase):
    """The owner's history in the page data (moved here with the routes from the marketing API)."""

    async def history(self) -> list[dict]:
        response = await self.call(OWNER, "GET", "/api/panel/broadcast", platform=True)
        self.assertTrue(response.headers["content-type"].startswith("application/json"))
        return response.json()["history"]

    async def test_an_active_send_can_only_be_stopped_and_a_finished_one_only_deleted(self) -> None:
        for status in ("running", "done", "queued", "cancelled"):
            self.session.add(BroadcastLog(audience="all", text="hello", total=10, ok_count=3, fail_count=1,
                                          review_count=2, created_by="owner", status=status))
        await self.session.commit()
        by_status = {row["status"]: row for row in await self.history()}
        self.assertTrue(by_status["running"]["is_active"])
        self.assertTrue(by_status["queued"]["is_active"])
        self.assertFalse(by_status["done"]["is_active"])
        self.assertFalse(by_status["cancelled"]["is_active"])
        self.assertEqual(by_status["running"]["review_count"], 2)
        self.assertEqual(by_status["done"]["audience_label"], "همه")

    async def test_the_text_is_cut_to_the_snippet_the_table_shows(self) -> None:
        self.session.add(BroadcastLog(audience="users", text="x" * 500, total=1, created_by="owner", status="done"))
        await self.session.commit()
        row = (await self.history())[0]
        self.assertEqual(len(row["text_snippet"]), 120)
        self.assertTrue(row["text_truncated"])

    async def test_hostile_text_is_returned_as_plain_data(self) -> None:
        self.session.add(BroadcastLog(audience="all", text="<script>alert(1)</script>", total=1, created_by="owner", status="done"))
        await self.session.commit()
        self.assertEqual((await self.history())[0]["text_snippet"], "<script>alert(1)</script>")

    async def test_the_history_is_bounded_to_the_newest_forty_and_leaves_shop_rows_out(self) -> None:
        self.session.add_all(BroadcastLog(audience="all", text=f"m{i}", total=1, created_by="owner", status="done") for i in range(55))
        self.session.add(BroadcastLog(shop_id=SHOP, audience="all", text="shop-row", total=1, status="done"))
        await self.session.commit()
        rows = await self.history()
        self.assertEqual(len(rows), 40)
        self.assertEqual(rows[0]["text_snippet"], "m54")
        self.assertNotIn("shop-row", [row["text_snippet"] for row in rows])


if __name__ == "__main__":
    unittest.main()
