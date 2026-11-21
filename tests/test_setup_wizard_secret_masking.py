"""Re-running the setup wizard with the secret fields left blank keeps the previously saved secret.

The wizard never receives the saved bot token or PasarGuard password (``/setup/data`` only says whether
each is saved; see tests/test_panel_ops_api.py), so a blank submit has to mean "keep the saved value"
instead of erroring out or wiping it.
"""

from __future__ import annotations

import unittest
from unittest.mock import patch

from starlette.requests import Request


class SetupBotEmptyTokenKeepsPreviousTests(unittest.IsolatedAsyncioTestCase):
    async def _call_setup_bot(self, *, submitted_token: str, existing_token: str):
        import app.api.app as app_module

        # setup_bot is a closure inside create_api_app(); reach it through the
        # actual FastAPI app instance instead of re-implementing its logic.
        route = None
        app = app_module.create_api_app()
        for r in app.routes:
            if getattr(r, "path", None) == "/setup/bot":
                route = r
                break
        self.assertIsNotNone(route, "POST /setup/bot route not found")

        class _FakeRequest(Request):
            def __init__(self, form_data):
                super().__init__(
                    {
                        "type": "http",
                        "method": "POST",
                        "path": "/setup/bot",
                        "headers": [],
                        "query_string": b"",
                        "app": None,
                    }
                )
                self._form_data = form_data

            async def form(self, *a, **k):
                return self._form_data

        with (
            patch.object(app_module, "is_setup_complete", return_value=False),
            patch.object(app_module, "begin_setup", return_value=None),
            patch.object(app_module, "update_env_keys", return_value=None) as mocked_save,
            patch.object(app_module, "ensure_web_secret", return_value="x" * 32),
            patch.object(
                app_module,
                "current_setup_values",
                return_value={"BOT_TOKEN": existing_token},
            ),
        ):
            resp = await route.endpoint(
                request=_FakeRequest({}),
                bot_token=submitted_token,
                bot_username="shopbot",
                admin_ids="123456789",
            )
        return resp, mocked_save

    async def test_blank_token_reuses_existing_real_token(self):
        real_token = "123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw"
        resp, mocked_save = await self._call_setup_bot(submitted_token="", existing_token=real_token)
        self.assertEqual(resp.status_code, 303)
        self.assertIn("step=3", resp.headers["location"])
        mocked_save.assert_called_once()
        saved = mocked_save.call_args.args[0]
        self.assertEqual(saved["BOT_TOKEN"], real_token)

    async def test_blank_token_with_no_existing_token_is_rejected(self):
        resp, mocked_save = await self._call_setup_bot(submitted_token="", existing_token="")
        # A plain post goes back to the bot step with the reason; a panel fetch gets it as JSON.
        self.assertEqual(resp.status_code, 303)
        self.assertIn("step=2", resp.headers["location"])
        self.assertIn("err=", resp.headers["location"])
        mocked_save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
