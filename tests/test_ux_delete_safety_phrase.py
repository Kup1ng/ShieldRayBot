"""VPN deletes stay simple confirm (pre-v10); account deletes keep typed reason."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class VpnDeleteSimpleConfirmTests(unittest.TestCase):

    def test_service_delete_is_simple_confirm(self):
        html = (ROOT / "app/web/templates/_user_edit_body.html").read_text(encoding="utf-8")
        self.assertIn("/services/{{ s.service.id }}/delete", html)
        self.assertNotIn("data-confirm-phrase", html)


    def test_bot_delete_ask_is_simple_yes_cancel(self):
        bot = (ROOT / "app/bot/handlers/admin_pg_users.py").read_text(encoding="utf-8")
        start = bot.find("async def pg_user_del_ask")
        end = bot.find("async def pg_user_del(", start)
        block = bot[start:end]
        self.assertIn("بله، حذف شود", block)
        self.assertIn("انصراف", block)
        self.assertNotIn("فقط غیرفعال", block)


if __name__ == "__main__":
    unittest.main()
