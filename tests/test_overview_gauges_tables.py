"""Host gauges moved to bot/PG overviews; ACL + table column classes."""

from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class HostGaugesUnitTests(unittest.TestCase):

    def test_local_host_gauges_shape(self):
        from app.services.host_gauges import gauges_json, local_host_gauges

        g = local_host_gauges(wait_cpu=0.05)
        payload = gauges_json(g)
        for key in ("cpu_percent", "memory_percent", "cpu_tone", "mem_tone", "memory_ratio_text"):
            self.assertIn(key, payload)


class OverviewSurfaceTests(unittest.TestCase):

    def test_build_home_overview_skips_host_metrics(self):
        src = (ROOT / "app/services/home_overview.py").read_text(encoding="utf-8")
        self.assertIn("Host CPU/RAM live on bot/PG overviews", src)
        self.assertNotIn("metrics_task = asyncio.to_thread(host_metrics", src)


if __name__ == "__main__":
    unittest.main()
