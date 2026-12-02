"""v4.2.6 — bot PG nodes parity."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADMIN = (ROOT / "app/bot/handlers/admin.py").read_text(encoding="utf-8")
ADMIN_NODES = (ROOT / "app/bot/handlers/admin_pg_nodes.py").read_text(encoding="utf-8")
BOT_INIT = (ROOT / "app/bot/__init__.py").read_text(encoding="utf-8")


class BotPgNodesParityTests(unittest.TestCase):
    def test_router_registered(self):
        self.assertIn("admin_pg_nodes", BOT_INIT)
        self.assertIn("admin_pg_nodes.router", BOT_INIT)

    def test_nodes_ops_callbacks(self):
        for needle in (
            "adm:pg:nodes",
            "adm:pg:nreconall",
            "adm:pg:ncreate",
            "adm:pg:nsync:",
            "adm:pg:nreset:",
            "adm:pg:ntog:",
            "adm:pg:ndel:",
            "adm:pg:recon:",
            "reconnect_all_nodes",
            "sync_node",
            "reset_node",
            "modify_node",
            "delete_node",
            "create_node",
        ):
            self.assertIn(needle, ADMIN_NODES)

    def test_admin_no_longer_owns_node_handlers(self):
        self.assertNotIn('@router.callback_query(F.data == "adm:pg:nodes")', ADMIN)
        self.assertNotIn("adm:pg:recon:", ADMIN)


class VersionTests(unittest.TestCase):
    def test_version(self):
        from app.version import __version__
        from app.services.updates import is_same_or_newer

        self.assertTrue(is_same_or_newer(__version__, "0.1.0"))
        self.assertEqual((ROOT / "VERSION").read_text(encoding="utf-8").strip(), __version__)


if __name__ == "__main__":
    unittest.main()
