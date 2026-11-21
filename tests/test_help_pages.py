"""The public help guide: /help/ and /help/<topic>/ come from the exported React pages and need no login."""

from __future__ import annotations

import tempfile
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import httpx

from app.api import spa_pages
from app.api.app import create_api_app
from app.services.guide_catalog import TOPICS

SCRIPT_PAGE = '<!DOCTYPE html><html><head><meta charSet="utf-8"/></head><body>{marker}<script>boot()</script></body></html>'


def _write_page(root: Path, name: str, marker: str) -> None:
    page = root / name
    page.mkdir(parents=True, exist_ok=True)
    (page / "index.html").write_text(SCRIPT_PAGE.format(marker=marker), encoding="utf-8")


@contextmanager
def exported_guide() -> Iterator[Path]:
    """A temporary export holding the guide home and one page per topic, each with its own marker."""
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        _write_page(root, "help", "guide-home")
        for meta in TOPICS.values():
            _write_page(root, f"help/{meta['slug']}", f"guide-page-{meta['slug']}")
        spa_pages._cache.clear()
        with patch.object(spa_pages, "SPA_DIR", root):
            try:
                yield root
            finally:
                spa_pages._cache.clear()


class HelpPagesTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.setup_done = patch("app.api.app.is_setup_complete", return_value=True)
        self.setup_done.start()
        self.addCleanup(self.setup_done.stop)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_api_app()), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    async def test_the_home_page_is_public_and_comes_from_the_export(self) -> None:
        with exported_guide():
            response = await self.client.get("/help/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("guide-home", response.text)
        self.assertEqual(response.headers["cache-control"], "no-store, private")

    async def test_every_topic_serves_its_own_page_without_a_session(self) -> None:
        with exported_guide():
            for meta in TOPICS.values():
                with self.subTest(slug=meta["slug"]):
                    response = await self.client.get(f"/help/{meta['slug']}/")
                    self.assertEqual(response.status_code, 200)
                    self.assertIn(f"guide-page-{meta['slug']}", response.text)

    async def test_the_page_keeps_the_security_headers_and_script_nonce(self) -> None:
        with exported_guide():
            response = await self.client.get("/help/start/")
        policy = response.headers["content-security-policy"]
        self.assertIn("'nonce-", policy)
        token = policy.split("'nonce-", 1)[1].split("'", 1)[0]
        self.assertIn(f'<script nonce="{token}">', response.text)
        self.assertEqual(response.headers["x-frame-options"], "DENY")

    async def test_help_without_a_slash_redirects_to_the_home_page(self) -> None:
        response = await self.client.get("/help")
        self.assertEqual(response.status_code, 307)
        self.assertEqual(response.headers["location"], "/help/")

    async def test_an_unknown_topic_is_a_404_even_when_the_export_has_the_folder(self) -> None:
        with exported_guide() as root:
            _write_page(root, "help/secret", "not-a-topic")
            for path in ("/help/secret/", "/help/nope/", "/help/start/extra/", "/help/..%2fstatus/", "/help/%2e%2e/"):
                with self.subTest(path=path):
                    response = await self.client.get(path)
                    self.assertEqual(response.status_code, 404)
                    self.assertNotIn("not-a-topic", response.text)

    async def test_a_missing_export_answers_503_not_a_crash(self) -> None:
        with tempfile.TemporaryDirectory() as empty, patch.object(spa_pages, "SPA_DIR", Path(empty)):
            spa_pages._cache.clear()
            home = await self.client.get("/help/")
            topic = await self.client.get("/help/start/")
        self.assertEqual(home.status_code, 503)
        self.assertEqual(topic.status_code, 503)

    async def test_the_guide_stays_reachable_before_the_setup_is_finished(self) -> None:
        self.setup_done.stop()
        with patch("app.api.app.is_setup_complete", return_value=False), exported_guide():
            response = await self.client.get("/help/roles/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("guide-page-roles", response.text)
        self.setup_done.start()
