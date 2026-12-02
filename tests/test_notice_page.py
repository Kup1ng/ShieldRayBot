"""The public notice page: the exported React shell plus a safely escaped notice, with the right status code."""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx

from app.api import spa_pages
from app.api.notice_page import (
    Notice,
    NoticeGuide,
    NoticeLink,
    NoticeStep,
    notice_meta,
    notice_response,
    status_response,
)
from tests.notice_helpers import exported_notice_shell, notice_payload

HOSTILE = '"><script>alert(1)</script><img src=x onerror=alert(2)>'


class NoticeInjectionTests(unittest.TestCase):
    def test_the_notice_is_written_into_the_head_and_read_back_unchanged(self) -> None:
        notice = Notice(tone="warn", title="در حال بررسی", message="پیام", details=("الف", "ب"), brand="ShieldRay")
        with exported_notice_shell():
            response = notice_response(notice, status_code=200)
        body = response.body.decode("utf-8")
        self.assertIn('<head><meta name="pg-notice"', body)
        self.assertEqual(response.headers["cache-control"], "no-store")
        payload = notice_payload(body)
        self.assertEqual(payload["tone"], "warn")
        self.assertEqual(payload["details"], ["الف", "ب"])
        self.assertIsNone(payload["primary"])

    def test_hostile_text_never_leaves_the_attribute_or_becomes_markup(self) -> None:
        notice = Notice(
            tone="error",
            title=HOSTILE,
            message=HOSTILE,
            guide=NoticeGuide(heading=HOSTILE, steps=(NoticeStep(HOSTILE, HOSTILE, HOSTILE),), note=HOSTILE),
            primary=NoticeLink(HOSTILE, HOSTILE),
        )
        with exported_notice_shell():
            body = notice_response(notice, status_code=500).body.decode("utf-8")
        self.assertNotIn("<script>alert", body)
        self.assertNotIn("<img", body)
        # Only the shell's own meta tag and ours: nothing broke out of the attribute to add another element.
        self.assertEqual(body.count("<meta"), 2)
        self.assertEqual(notice_payload(body)["title"], HOSTILE)

    def test_the_status_code_is_the_one_asked_for(self) -> None:
        notice = Notice(tone="404", title="پیدا نشد")
        with exported_notice_shell():
            for status in (200, 400, 403, 404, 413, 500):
                self.assertEqual(notice_response(notice, status_code=status).status_code, status)

    def test_a_missing_export_still_answers_with_plain_text_and_the_same_status(self) -> None:
        with TemporaryDirectory() as empty, patch.object(spa_pages, "SPA_DIR", Path(empty)):
            spa_pages._cache.clear()
            response = notice_response(Notice(tone="403", title="دسترسی مجاز نیست", message="وارد شوید"), status_code=403)
        self.assertEqual(response.status_code, 403)
        self.assertTrue(response.headers["content-type"].startswith("text/plain"))
        self.assertIn("دسترسی مجاز نیست", response.body.decode("utf-8"))

    def test_a_shell_without_a_head_still_opens(self) -> None:
        with exported_notice_shell("<html><body>status-shell</body></html>"):
            response = notice_response(Notice(tone="ok", title="x"), status_code=200)
        self.assertIn("status-shell", response.body.decode("utf-8"))

    def test_meta_tag_is_a_single_attribute_value(self) -> None:
        tag = notice_meta(Notice(tone="ok", title='a"b<c>&'))
        self.assertEqual(tag.count('content="'), 1)
        self.assertNotIn("<c>", tag)


class StatusResponseTests(unittest.TestCase):
    def test_the_http_status_follows_a_numeric_code_and_the_default_buttons_are_kept(self) -> None:
        with exported_notice_shell():
            response = status_response(code=404, title="صفحه پیدا نشد", message="m")
            payload = notice_payload(response.body.decode("utf-8"))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(payload["tone"], "404")
        self.assertEqual(payload["primary"]["href"], "/home")
        self.assertEqual(payload["secondary"]["href"], "/logout")
        self.assertTrue(payload["brand"] and payload["version"])
        self.assertTrue(payload["footer"])

    def test_a_named_tone_answers_200_and_empty_hrefs_drop_the_buttons(self) -> None:
        with exported_notice_shell():
            response = status_response(code="ok", title="t", message="m", primary_href="", secondary_href="")
            payload = notice_payload(response.body.decode("utf-8"))
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(payload["primary"])
        self.assertIsNone(payload["secondary"])

    def test_the_setup_gate_guide_carries_its_command_under_the_second_step(self) -> None:
        guide = NoticeGuide(heading="h", steps=(NoticeStep("1"), NoticeStep("2", "b", "bash pgclock.sh status")))
        with exported_notice_shell():
            payload = notice_payload(status_response(code=403, title="t", message="m", guide=guide).body.decode("utf-8"))
        self.assertEqual(payload["guide"]["steps"][1]["code"], "bash pgclock.sh status")


class NoticeThroughTheAppTests(unittest.IsolatedAsyncioTestCase):
    """Error pages come out of the real app without a database: the notice carries everything."""

    async def _app_client(self, directory: str) -> httpx.AsyncClient:
        from app.api import app as api

        patches = [
            patch.object(api, "DATA_DIR", Path(directory)),
            patch.object(api, "is_setup_complete", return_value=True),
            patch.object(api, "ensure_web_secret", return_value="test-web-secret"),
            patch("app.services.ssl_certs.ensure_dirs"),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        app = api.create_api_app()
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(client.aclose)
        return client

    async def test_an_unknown_address_is_the_404_notice_and_needs_no_database(self) -> None:
        with TemporaryDirectory() as directory, exported_notice_shell():
            client = await self._app_client(directory)
            with patch("app.db.session.SessionLocal", side_effect=AssertionError("the status page must not open a session")):
                response = await client.get("/no-such-page", headers={"accept": "text/html"})
        self.assertEqual(response.status_code, 404)
        payload = notice_payload(response.text)
        self.assertEqual(payload["tone"], "404")
        self.assertEqual(payload["title"], "صفحه پیدا نشد")

    async def test_a_panel_fetch_never_receives_the_html_page(self) -> None:
        with TemporaryDirectory() as directory, exported_notice_shell():
            client = await self._app_client(directory)
            response = await client.get("/no-such-page", headers={"x-panel-fetch": "1"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["ok"], False)
        self.assertNotIn("pg-notice", response.text)


if __name__ == "__main__":
    unittest.main()
