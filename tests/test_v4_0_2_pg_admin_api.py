"""v4.0.2 — PG admin API case/by-id fix + node/admin parity."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import AsyncMock


ROOT = Path(__file__).resolve().parents[1]


class ModifyAdminByIdTests(unittest.IsolatedAsyncioTestCase):
    async def test_prefers_by_id_after_case_insensitive_lookup(self):
        from app.services.pasarguard import PasarGuardClient

        client = PasarGuardClient.__new__(PasarGuardClient)
        client.get_admin = AsyncMock(
            return_value={"id": 84104, "username": "Hamidrt"}
        )
        client.request = AsyncMock(return_value={"ok": True})
        out = await PasarGuardClient.modify_admin(
            client, "hamidrt", {"password": "AaBb12!secretXX"}
        )
        self.assertEqual(out, {"ok": True})
        client.request.assert_awaited_once_with(
            "PUT", "/api/admin/by-id/84104", json={"password": "AaBb12!secretXX"}
        )

    async def test_falls_back_to_exact_username_path(self):
        from app.services.pasarguard import PasarGuardClient, PasarGuardError

        client = PasarGuardClient.__new__(PasarGuardClient)
        client.get_admin = AsyncMock(
            return_value={"id": 7, "username": "Clock"}
        )

        async def _req(method, path, **kwargs):
            if "by-id" in path:
                raise PasarGuardError("gone", 404)
            if "by-username" in path:
                raise PasarGuardError("gone", 405)
            return {"username": "Clock"}

        client.request = AsyncMock(side_effect=_req)
        out = await PasarGuardClient.modify_admin(
            client, "clock", {"password": "AaBb12!secretXX"}
        )
        self.assertEqual(out["username"], "Clock")
        paths = [c.args[1] for c in client.request.await_args_list]
        self.assertIn("/api/admin/Clock", paths)


class NodeParityContract(unittest.TestCase):

    def test_role_actions_include_node_delete(self):
        src = (ROOT / "app/services/pg_access.py").read_text(encoding="utf-8")
        block = src[src.find("def map_pg_role_actions") : src.find("def map_pg_role_writes")]
        self.assertIn('"delete"', block)
        self.assertIn("nodes", block)


if __name__ == "__main__":
    unittest.main()
