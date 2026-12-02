"""Broadcast audience targeting — dual-role reseller receives «کاربران عادی»."""

from __future__ import annotations

import unittest
from pathlib import Path


class BroadcastAudienceContractTests(unittest.TestCase):
    def test_users_audience_includes_reseller_role(self):
        src = Path("app/services/broadcast.py").read_text(encoding="utf-8")
        block = src.split("async def list_broadcast_targets", 1)[1].split(
            "async def list_broadcast_history", 1
        )[0]
        self.assertIn("Role.USER.value", block)
        self.assertIn("Role.RESELLER.value", block)
        self.assertIn("role.in_", block)
        # Must not be USER-only filter for «کاربران عادی»
        self.assertNotIn(
            "q = q.where(BotUser.role == Role.USER.value)",
            block,
        )


if __name__ == "__main__":
    unittest.main()
