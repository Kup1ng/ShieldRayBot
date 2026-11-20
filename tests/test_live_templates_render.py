"""The four Jinja pages the panel still serves render through the app's own environment without an undefined name."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from starlette.requests import Request

from app.api.app import render
from app.api.status_render import templates as status_templates
from app.services.marketing_nav import marketing_hub_sections, marketing_sections

OWNER = {"role": "admin", "permissions": [], "web_owner": True, "username": "owner"}


def _request(path: str) -> Request:
    return Request(
        {
            "type": "http",
            "asgi": {"version": "3"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "https",
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "headers": [(b"host", b"example.test")],
            "client": ("127.0.0.1", 123),
            "server": ("example.test", 443),
            "state": {},
        }
    )


def _page(name: str, path: str, **context: object) -> str:
    return render(_request(path), name, dict(context)).body.decode("utf-8")


class LiveTemplatesRenderTests(unittest.TestCase):
    def test_login_renders_with_an_error(self) -> None:
        html = _page("login.html", "/login", error="رمز اشتباه است")
        self.assertIn("رمز اشتباه است", html)
        self.assertIn("auth-panel", html)

    def test_setup_renders_the_first_run_form(self) -> None:
        html = _page("setup.html", "/setup", values={}, flash_err="خطای آزمایشی")
        self.assertIn("setup-panel", html)
        self.assertIn("خطای آزمایشی", html)

    def test_marketing_list_renders_for_the_owner(self) -> None:
        sections = marketing_sections(OWNER)
        html = _page(
            "marketing.html", "/marketing", staff=OWNER, marketing_sections=sections, hub=marketing_hub_sections(sections)
        )
        self.assertIn('class="settings-hub', html)
        self.assertIn('data-side-nav', html)

    def test_status_page_renders_its_card(self) -> None:
        request = SimpleNamespace(url=SimpleNamespace(path="/x"), query_params={}, state=SimpleNamespace(), cookies={})
        html = status_templates.get_template("panel_status.html").render(
            request=request, code="404", title="پیدا نشد", message="صفحه‌ای نیست", watermark="404", kicker="HTTP 404",
            kicker_ltr=True, ref=None, primary_href="/home", primary_label="داشبورد", primary_fallback_href="",
            secondary_href="", secondary_label="", guide_heading="", guide_steps=[], code_block="", guide_note="",
            body_html="", show_close_button=False, close_button_label="بستن", footer=None, http_status=404,
            app_version="test", pwa_name="ShieldRay",
        )
        self.assertIn("panel-status-card", html)
        self.assertIn("پیدا نشد", html)


if __name__ == "__main__":
    unittest.main()
