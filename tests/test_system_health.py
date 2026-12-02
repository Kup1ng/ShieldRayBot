"""«سلامت سیستم»: only the owner opens it, every line reads its state without breaking the page, and each
check turns its measurement into the right tone."""

from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from sqlalchemy.exc import OperationalError

from app.services import system_health as health
from app.services.job_metrics import JobMetrics
from tests.test_update_owner_only import OWNER_SESSION, SHOP_SESSION, RoutesHarness

def line_tones(body: dict) -> list[tuple[str, str]]:
    return [(item["key"], item["tone"]) for group in body["groups"] for item in group["items"]]


class HealthPageTests(RoutesHarness):
    async def get(self, session_payload: dict, path: str = "/api/panel/tools/health"):
        cookie = f"session={self.signer.dumps(session_payload)}"
        return await self.client.get(path, headers={"cookie": cookie})

    async def test_the_owner_sees_every_line_and_the_list_offers_the_page(self) -> None:
        with patch.object(health, "bot_status", AsyncMock(return_value={"state": "ok", "username": "shopbot"})):
            response = await self.get(OWNER_SESSION)
        self.assertEqual(response.status_code, 200)
        stuck = ["settlements", "deliveries", "freezes", "cashback", "transfers", "link_resets"]
        self.assertEqual([key for key, _ in line_tones(response.json())], [*health.CHECKS, *stuck])
        listing = (await self.get(OWNER_SESSION, "/api/panel/tools")).json()
        self.assertIn("/tools/health", [row["href"] for section in listing["sections"] for row in section["rows"]])

    async def test_every_line_carries_the_fields_the_page_draws(self) -> None:
        with patch.object(health, "bot_status", AsyncMock(return_value={"state": "ok", "username": "shopbot"})):
            body = (await self.get(OWNER_SESSION)).json()
        line = body["groups"][0]["items"][0]
        self.assertEqual(set(line), {"key", "label", "icon", "tone", "tone_label", "summary", "href", "action",
                                     "confirm", "confirm_title", "confirm_label", "confirm_phrase"})
        self.assertTrue(line["icon"].startswith("solar:"))
        self.assertEqual((line["action"], line["confirm"]), ("", ""))

    async def test_a_shop_is_refused_the_page_and_its_data(self) -> None:
        response = await self.get(SHOP_SESSION)
        self.assertNotEqual(response.status_code, 200)
        self.assertNotEqual((await self.get(SHOP_SESSION, "/tools/health")).status_code, 200)

    async def test_a_check_that_breaks_reads_not_checked_and_the_page_still_renders(self) -> None:
        with patch.object(health, "check_disk", AsyncMock(side_effect=OSError("disk gone /secret/path"))),                 patch.object(health, "bot_status", AsyncMock(return_value={"state": "neutral", "detail": "بررسی نشد"})):
            response = await self.get(OWNER_SESSION)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(dict(line_tones(response.json()))["disk"], "neutral")
        self.assertNotIn("/secret/path", response.text)


class DatabaseCheckTests(IsolatedAsyncioTestCase):
    async def test_schema_behind_the_code_is_a_warning(self) -> None:
        session = AsyncMock()
        session.scalars.return_value = SimpleNamespace(all=lambda: ["0001_old"])
        with patch.object(health, "_code_heads", return_value=("0130_new",)):
            item = await health.check_database(session)
        self.assertEqual(item.tone, health.WARN)

    async def test_a_database_that_fails_is_an_error_and_the_session_is_rolled_back(self) -> None:
        session = AsyncMock()
        session.execute.side_effect = OperationalError("SELECT 1", {}, Exception("password=hunter2"))
        with patch.object(health, "rollback_quiet", AsyncMock()) as rollback:
            item = await health._database(session)
        self.assertEqual(item.tone, health.ERR)
        self.assertNotIn("hunter2", item.summary)
        rollback.assert_awaited_once_with(session)


class FileCheckTests(IsolatedAsyncioTestCase):
    async def test_free_disk_thresholds(self) -> None:
        gib = 1024**3
        for free, tone in ((0.5 * gib, health.ERR), (2 * gib, health.WARN), (10 * gib, health.OK)):
            with self.subTest(free=free), patch.object(health.shutil, "disk_usage", return_value=SimpleNamespace(free=free)):
                self.assertEqual((await health.check_disk()).tone, tone)

    async def test_backup_age(self) -> None:
        with TemporaryDirectory() as folder:
            backups = Path(folder)
            with patch.object(health, "BACKUP_DIR", backups):
                self.assertEqual((await health.check_backup()).tone, health.WARN)
                archive = backups / f"{health.BACKUP_PREFIX}1.zip"
                archive.write_bytes(b"")
                self.assertEqual((await health.check_backup()).tone, health.OK)
                old = time.time() - timedelta(days=3).total_seconds()
                os.utime(archive, (old, old))
                self.assertEqual((await health.check_backup()).tone, health.WARN)

    async def test_certificate_states(self) -> None:
        now = datetime.now(timezone.utc)
        cases = (
            ({"ssl_enabled": False}, health.NEUTRAL),
            ({"ssl_enabled": True, "expires_at": None}, health.WARN),
            ({"ssl_enabled": True, "expires_at": (now - timedelta(days=1)).isoformat()}, health.ERR),
            ({"ssl_enabled": True, "expires_at": (now + timedelta(days=5)).isoformat()}, health.WARN),
            ({"ssl_enabled": True, "expires_at": (now + timedelta(days=60)).isoformat()}, health.OK),
        )
        for status, tone in cases:
            with self.subTest(status=status), patch.object(health, "cert_status", return_value=status):
                self.assertEqual((await health.check_certificate()).tone, tone)


class LiveStateCheckTests(IsolatedAsyncioTestCase):
    async def test_jobs_whose_last_run_failed_are_named(self) -> None:
        metrics = JobMetrics()
        for job in ("crypto_rate_refresh", "order_purge"):
            metrics.mark_started(job)
            metrics.mark_finished(job, succeeded=True)
        with patch.object(health, "job_metrics", metrics):
            self.assertEqual((await health.check_jobs()).tone, health.OK)
            metrics.mark_started("order_purge")
            metrics.mark_finished("order_purge", succeeded=False)
            item = await health.check_jobs()
        self.assertEqual(item.tone, health.ERR)
        self.assertIn("پاکسازی سفارش‌های قدیمی", item.summary)
        self.assertNotIn("نرخ رمزارز", item.summary)

    async def test_pasarguard_link_states(self) -> None:
        now = datetime.now(timezone.utc)
        cases = (
            ({"last_ok_at": None}, health.NEUTRAL),
            ({"last_ok_at": now.isoformat(), "recent_failure_count": 0}, health.OK),
            ({"last_ok_at": now.isoformat(), "recent_failure_count": 3}, health.WARN),
            ({"last_ok_at": (now - timedelta(minutes=10)).isoformat(), "recent_failure_count": 3}, health.ERR),
        )
        for snap, tone in cases:
            with self.subTest(snap=snap), patch.object(health.pg_link_health, "snapshot", return_value=snap):
                self.assertEqual((await health.check_pasarguard()).tone, tone)
