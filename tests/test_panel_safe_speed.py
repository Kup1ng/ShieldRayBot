"""Contract tests for safe panel speed work (timing, shell-first, display timeouts)."""

from __future__ import annotations

import asyncio
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]


class PanelTimingTests(unittest.TestCase):
    def test_should_time_home_pages(self):
        from app.services.panel_timing import should_time

        self.assertTrue(should_time("/home"))
        self.assertTrue(should_time("/home/body"))
        self.assertFalse(should_time("/static/panel.js"))
        self.assertFalse(should_time("/login"))

    def test_mark_computes_auth_and_page(self):
        from app.services.panel_timing import begin, finish_log, mark, server_timing_header

        req = MagicMock()
        req.url.path = "/home"
        req.state = MagicMock()
        begin(req)
        mark(req, "handler")
        mark(req, "page_data")
        snap = finish_log(req, status_code=200)
        self.assertIsNotNone(snap)
        assert snap is not None
        self.assertIn("total_ms", snap)
        self.assertIn("auth_ms", snap)
        self.assertIn("page_ms", snap)
        hdr = server_timing_header(snap)
        self.assertIsNotNone(hdr)
        assert hdr is not None
        self.assertIn("total;dur=", hdr)


class PanelDisplayTimeoutTests(unittest.IsolatedAsyncioTestCase):
    async def test_timeout_returns_fallback_not_raise(self):
        from app.services.panel_display_timeout import display_await

        async def slow():
            await asyncio.sleep(5)
            return "done"

        out = await display_await(slow(), fallback={"unchecked": True}, label="t")
        self.assertEqual(out, {"unchecked": True})

    async def test_success_passes_through(self):
        from app.services.panel_display_timeout import display_await

        async def ok():
            return {"ok": True}

        out = await display_await(ok(), fallback={"unchecked": True}, label="t")
        self.assertEqual(out, {"ok": True})


class PanelShellFirstContractTests(unittest.TestCase):
    def test_home_widgets_use_require_staff(self):
        src = (ROOT / "app/api/panel_home_api.py").read_text(encoding="utf-8")
        self.assertIn('@app.get("/api/panel/home/widgets")', src)
        # The widgets endpoint must re-run require_staff (not inherit the page's auth).
        widgets = src[src.find("async def panel_home_widgets") : src.find("async def panel_dashboard")]
        self.assertIn("Depends(require_staff)", widgets)

    def test_home_shell_after_require_staff(self):
        src = (ROOT / "app/api/home_pages.py").read_text(encoding="utf-8")
        home = src[src.find("async def home_dashboard(") : src.find("async def home_metrics_json")]
        # Auth first, then the presentation router, then the shell page.
        self.assertLess(home.find("Depends(require_staff)"), home.find("resolve_staff_home"))
        api = (ROOT / "app/api/panel_home_api.py").read_text(encoding="utf-8")
        shell = api[api.find("async def panel_home(") : api.find("async def panel_home_widgets")]
        self.assertLess(shell.find("Depends(require_staff)"), shell.find("home_shell_context"))


    def test_home_body_skips_sidebar_unread(self):
        from app.services.panel_tickets import should_skip_unread_count

        self.assertTrue(should_skip_unread_count("/home/body", "GET"))
        self.assertFalse(should_skip_unread_count("/home", "GET"))


    def test_middleware_registered_observation_only(self):
        src = (ROOT / "app/api/app.py").read_text(encoding="utf-8")
        self.assertIn("panel_timing_middleware", src)
        self.assertIn("Observation-only timing", src)

    def test_guardrails_untouched(self):
        """Hard security surfaces must not be edited by this speed work."""
        # Spot-check: require_staff definition still present; this file is huge —
        # we only assert timing middleware does not wrap/replace require_staff.
        src = (ROOT / "app/api/app.py").read_text(encoding="utf-8")
        self.assertIn("async def require_staff(", src)
        timing = src[src.find("panel_timing_middleware") : src.find("async def security_headers")]
        self.assertNotIn("require_staff", timing)

    def test_home_body_ops_use_isolated_parallel_sessions(self):
        src = (ROOT / "app/api/home_pages.py").read_text(encoding="utf-8")
        self.assertIn("async def _parallel_home_ops(", src)
        self.assertIn("async with SessionLocal() as s:", src)
        self.assertIn("asyncio.gather(_funnel(), _periods(), _action())", src)
        # Must not gather concurrent work on the request session.
        self.assertNotIn(
            "await asyncio.gather(\n                _safe_funnel(session",
            src,
        )


if __name__ == "__main__":
    unittest.main()


