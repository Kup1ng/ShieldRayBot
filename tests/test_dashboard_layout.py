"""Dashboard order, the connection banner, page counters and the bot reason (DESIGN_SYSTEM.md §6, §6-3)."""

from __future__ import annotations

import unittest
from unittest.mock import patch


from app.api.app import templates
from app.services import home_overview

ENV = templates.env


def render(body: str, **ctx: object) -> str:
    imports = '{% from "_home_widgets.html" import connection_banner %}{% from "macros.html" import stat_strip %}'
    return ENV.from_string(imports + body).render(**ctx).strip()


class _Response:
    def __init__(self, payload: object) -> None:
        self._payload = payload

    def json(self) -> object:
        return self._payload


class _Client:
    def __init__(self, payload: object) -> None:
        self._payload = payload

    async def get(self, url: str) -> _Response:
        return _Response(self._payload)


class BotReasonTests(unittest.IsolatedAsyncioTestCase):
    async def test_telegram_description_is_logged_not_shown(self) -> None:
        payload = {"ok": False, "error_code": 401, "description": "Unauthorized <provider text>"}
        with patch.object(home_overview, "_telegram_http", return_value=_Client(payload)), \
                self.assertLogs(home_overview.__name__, "WARNING") as logs:
            result = await home_overview._probe_bot("123:abc")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], home_overview.BOT_REFUSED_MESSAGE)
        self.assertIn("Unauthorized", "".join(logs.output))
        self.assertNotIn("123:abc", "".join(logs.output))

    async def test_a_working_bot_reports_its_username(self) -> None:
        payload = {"ok": True, "result": {"username": "shop_bot", "first_name": "Shop", "id": 1}}
        with patch.object(home_overview, "_telegram_http", return_value=_Client(payload)):
            result = await home_overview._probe_bot("123:abc")
        self.assertEqual((result["ok"], result["username"], result["error"]), (True, "shop_bot", None))


if __name__ == "__main__":
    unittest.main()


