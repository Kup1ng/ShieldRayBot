"""Message variables are reached from a tab of the bot settings pages, not from a sidebar item."""

from __future__ import annotations

import unittest


from starlette.requests import Request

from app.services.users import DEFAULT_SETTINGS

OWNER = {
    "role": "admin",
    "permissions": [],
    "web_owner": True,
}
SHOP_STAFF = {"role": "reseller", "permissions": ["shop_settings"], "bot_user_id": 5}


def _request(path: str, query: bytes = b"") -> Request:
    return Request(
        {
            "type": "http",
            "asgi": {"version": "3"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "https",
            "path": path,
            "raw_path": path.encode(),
            "query_string": query,
            "headers": [(b"host", b"example.test")],
            "client": ("127.0.0.1", 123),
            "server": ("example.test", 443),
            "state": {},
        }
    )


def _page(name: str, path: str, staff: dict, *, query: bytes = b"", **extra) -> str:
    from app.api.app import render

    ctx = {"staff": staff, "values": dict(DEFAULT_SETTINGS), "groups": {}, "tab_groups": [], **extra}
    return render(_request(path, query), name, ctx).body.decode("utf-8")


def _sidebar(html: str) -> str:
    return html.split('data-side-nav>', 1)[1].split("</nav>", 1)[0]


class MessageVariablesEntryTests(unittest.TestCase):
    def test_settings_sidebar_item_stays_active_on_the_variables_page(self):
        html = _page("marketing.html", "/message-variables", OWNER)
        item = _sidebar(html).split('href="/settings"', 1)[1].split("</a>", 1)[0]
        self.assertIn("active", item)


if __name__ == "__main__":
    unittest.main()
