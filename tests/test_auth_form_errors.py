"""Sign-in and first-run setup answer every refusal as JSON for the React forms and as a redirect for a plain post.

The security behaviour around them stays: failed attempts count towards the lockout, a stale session cookie is
cleared, the session cookie is only issued on success, and the origin and CSRF guards still refuse a forged post.
"""

from __future__ import annotations

import re
import tempfile
import unittest
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import httpx
from itsdangerous import URLSafeTimedSerializer
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api import login_guard
from app.api.app import create_api_app
from app.db import Base
from tests.notice_helpers import exported_notice_shell, notice_payload
from tests.pgtest import pg_engine

SECRET = "test-web-secret"
FORM_HEADERS = {"origin": "http://test"}
PANEL_HEADERS = {"x-panel-fetch": "1", "accept": "application/json", "origin": "http://test"}
WRONG_LOGIN = "نام کاربری یا رمز عبور اشتباه است"
# A shop signs in with the web account the Owner made for it, never with a PasarGuard account.
OLD_PASARGUARD_LOGIN = ("همان یوزر پاسارگارد", "همان رمز پاسارگارد", "یوزر/رمز پاسارگارد", "نام پاسارگارد بماند")


def _error_of(response: httpx.Response) -> dict[str, str]:
    return {key: values[0] for key, values in parse_qs(urlsplit(response.headers["location"]).query).items()}


@contextmanager
def _isolated_lockouts(directory: Path) -> Iterator[None]:
    with (
        patch.object(login_guard, "_LOGIN_LOCK_FILE", directory / "login_lockouts.json"),
        patch.dict(login_guard._LOGIN_FAILURES, {}, clear=True),
        patch.dict(login_guard._IN_FLIGHT, {}, clear=True),
    ):
        yield


class AuthFormCase(unittest.IsolatedAsyncioTestCase):
    setup_complete = True

    async def asyncSetUp(self) -> None:
        from app.api import app as api

        self.api = api
        self.engine = pg_engine()
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.stack = ExitStack()
        directory = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(_isolated_lockouts(directory))
        self.stack.enter_context(exported_notice_shell())
        for target in (
            patch.object(api, "DATA_DIR", directory),
            patch.object(api, "SessionLocal", self.sessions),
            patch.object(api, "is_setup_complete", return_value=self.setup_complete),
            patch.object(api, "ensure_web_secret", return_value=SECRET),
            patch.object(api, "admin_session_version", return_value="v1"),
            patch.object(api, "revoke_setup_gate"),
            patch.object(api, "begin_setup"),
            patch.object(api, "ensure_setup_gate_token", return_value=""),
            patch.object(api, "setup_gate_cookie_max_age", return_value=0),
            patch.object(api, "current_setup_values", return_value={}),
            patch("app.services.ssl_certs.ensure_dirs"),
            patch("app.services.ssl_certs.https_is_active", return_value=False),
            patch("app.services.ssl_certs.public_panel_base_url", return_value=""),
        ):
            self.stack.enter_context(target)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_api_app()), base_url="http://test")

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        self.stack.close()
        await self.engine.dispose()

    async def login(self, username: str = "owner", password: str = "wrong", *, panel: bool = False) -> httpx.Response:
        headers = PANEL_HEADERS if panel else FORM_HEADERS
        with (
            patch.object(self.api, "verify_web_admin", side_effect=lambda user, pwd: pwd == "right-password"),
            patch.object(self.api, "load_web_admin", return_value={"username": "owner"}),
        ):
            return await self.client.post("/login", data={"username": username, "password": password}, headers=headers)


class LoginErrorTests(AuthFormCase):
    async def test_a_panel_fetch_gets_json_and_a_plain_post_is_redirected_with_the_message(self) -> None:
        panel = await self.login(panel=True)
        self.assertEqual(panel.status_code, 400)
        self.assertEqual(panel.json()["ok"], False)
        self.assertIn(WRONG_LOGIN, panel.json()["message"])
        for phrase in OLD_PASARGUARD_LOGIN:
            self.assertNotIn(phrase, panel.json()["message"])
        self.assertNotIn("session", panel.cookies)

        plain = await self.login()
        self.assertEqual(plain.status_code, 303)
        self.assertEqual(urlsplit(plain.headers["location"]).path, "/login")
        self.assertIn(WRONG_LOGIN, _error_of(plain)["err"])
        self.assertNotIn("session", plain.cookies)

    async def test_missing_fields_are_refused_without_a_raw_validation_error(self) -> None:
        panel = await self.client.post("/login", data={}, headers=PANEL_HEADERS)
        self.assertEqual(panel.status_code, 400)
        self.assertEqual(panel.json()["message"], "نام کاربری و رمز دسترسی الزامی است.")
        plain = await self.client.post("/login", data={"username": "owner"}, headers=FORM_HEADERS)
        self.assertEqual(plain.status_code, 303)
        self.assertEqual(_error_of(plain)["err"], "نام کاربری و رمز دسترسی الزامی است.")

    async def test_failures_count_towards_the_lockout_for_both_kinds_of_post(self) -> None:
        for attempt in range(8):
            response = await self.login(panel=bool(attempt % 2))
            self.assertIn(response.status_code, (303, 400), attempt)
        panel = await self.login(password="right-password", panel=True)
        self.assertEqual(panel.status_code, 429)
        self.assertEqual(panel.json()["ok"], False)
        self.assertNotIn("session", panel.cookies)
        plain = await self.login(password="right-password")
        self.assertEqual(plain.status_code, 303)
        self.assertIn("۱۵ دقیقه", _error_of(plain)["err"])
        self.assertNotIn("session", plain.cookies)

    async def test_a_hostile_message_is_only_ever_url_encoded_data(self) -> None:
        response = await self.login(username='"><script>alert(1)</script>')
        self.assertEqual(response.status_code, 303)
        self.assertNotIn("<", response.headers["location"])

    async def test_a_good_login_still_sets_the_session_and_lands_on_home(self) -> None:
        panel = await self.login(password="right-password", panel=True)
        self.assertEqual(panel.status_code, 200)
        self.assertEqual(panel.json(), {"ok": True, "message": "", "location": "/home"})
        payload = URLSafeTimedSerializer(SECRET, salt="pgclock-session").loads(panel.cookies["session"])
        self.assertEqual((payload["role"], payload["username"]), ("admin", "owner"))
        self.assertIn("httponly", panel.headers["set-cookie"].lower())

        self.client.cookies.clear()
        plain = await self.login(password="right-password")
        self.assertEqual(plain.status_code, 303)
        self.assertEqual(urlsplit(plain.headers["location"]).path, "/home")
        self.assertIn("session", plain.cookies)

    async def test_the_login_page_clears_a_stale_cookie_and_shows_the_form_for_an_error(self) -> None:
        with exported_notice_shell("<html><head></head><body>login-shell</body></html>") as spa:
            (spa / "login").mkdir()
            (spa / "login" / "index.html").write_text("<html><head></head><body>login-shell</body></html>", encoding="utf-8")
            self.client.cookies.set("session", "not-a-valid-session")
            stale = await self.client.get("/login")
            with_error = await self.client.get("/login?err=x")
        for response in (stale, with_error):
            self.assertEqual(response.status_code, 200)
            self.assertIn("login-shell", response.text)
            self.assertIn('session=""', response.headers["set-cookie"])

    async def test_a_forged_cross_site_post_with_a_session_is_still_refused_by_the_origin_guard(self) -> None:
        self.client.cookies.set("session", "anything")
        response = await self.client.post(
            "/login",
            data={"username": "owner", "password": "right-password"},
            headers={"origin": "https://evil.example"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(notice_payload(response.text)["title"], "درخواست امنیتی رد شد")


class SetupErrorTests(AuthFormCase):
    setup_complete = False

    async def test_a_refused_admin_step_is_json_for_the_wizard_and_a_redirect_to_that_step_otherwise(self) -> None:
        fields = {"username": "admin", "password": "Aa1!aaaaaaaa", "password_confirm": "different"}
        panel = await self.client.post("/setup/admin", data=fields, headers=PANEL_HEADERS)
        self.assertEqual(panel.status_code, 422)
        self.assertEqual(panel.json()["ok"], False)
        self.assertEqual(panel.json()["message"], "رمز عبور و تکرار آن یکسان نیستند.")

        plain = await self.client.post("/setup/admin", data=fields, headers=FORM_HEADERS)
        self.assertEqual(plain.status_code, 303)
        self.assertEqual(urlsplit(plain.headers["location"]).path, "/setup")
        self.assertEqual(_error_of(plain), {"step": "1", "err": "رمز عبور و تکرار آن یکسان نیستند."})

    async def test_every_step_names_itself_in_the_redirect(self) -> None:
        bot = await self.client.post("/setup/bot", data={"bot_token": " ", "admin_ids": "1"}, headers=FORM_HEADERS)
        self.assertEqual(_error_of(bot), {"step": "2", "err": "توکن ربات الزامی است."})
        other = await self.client.post("/setup/other", data={"pg_base_url": " "}, headers=FORM_HEADERS)
        self.assertEqual(_error_of(other)["step"], "3")
        self.assertEqual(other.status_code, 303)

    async def test_a_refused_step_writes_nothing(self) -> None:
        with patch.object(self.api, "save_web_admin") as save, patch.object(self.api, "update_env_keys") as env:
            await self.client.post(
                "/setup/admin",
                data={"username": "admin", "password": "weak", "password_confirm": "weak"},
                headers=PANEL_HEADERS,
            )
        save.assert_not_called()
        env.assert_not_called()

    async def test_a_remote_visitor_without_the_gate_token_still_gets_the_status_notice(self) -> None:
        remote = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_api_app(), client=("203.0.113.9", 4000)), base_url="http://test"
        )
        self.addAsyncCleanup(remote.aclose)
        response = await remote.get("/setup")
        self.assertEqual(response.status_code, 403)
        notice = notice_payload(response.text)
        self.assertEqual(notice["title"], "راه‌اندازی اولیه")
        steps = notice["guide"]["steps"]
        self.assertEqual(len(steps), 3)
        self.assertEqual(steps[1]["code"], 'cd "$(cat /usr/local/lib/pgclockbot/install_root)"\nbash pgclock.sh status')
        self.assertNotIn("<code", response.text)
        self.assertIsNone(notice["primary"])


class SecurityGuardTests(AuthFormCase):
    """The guards every page sits behind: CSRF for session posts, and the script nonce of the CSP."""

    async def test_a_session_post_without_the_csrf_token_is_refused_as_json_or_a_status_page(self) -> None:
        self.client.cookies.set("session", "anything")
        self.client.cookies.set("csrf", "token")
        panel = await self.client.post("/logout", headers=PANEL_HEADERS)
        self.assertEqual(panel.status_code, 403)
        self.assertEqual(panel.json()["ok"], False)
        plain = await self.client.post("/logout", headers=FORM_HEADERS)
        self.assertEqual(plain.status_code, 403)
        self.assertEqual(notice_payload(plain.text)["title"], "درخواست امنیتی رد شد")

    async def test_a_session_post_with_a_wrong_token_is_refused_and_the_matching_one_passes(self) -> None:
        self.client.cookies.set("session", "anything")
        self.client.cookies.set("csrf", "token")
        wrong = await self.client.post("/logout", headers={**FORM_HEADERS, "x-csrf-token": "other"})
        self.assertEqual(wrong.status_code, 403)
        right = await self.client.post("/logout", headers={**FORM_HEADERS, "x-csrf-token": "token"})
        self.assertEqual(right.status_code, 303)
        self.assertEqual(right.headers["location"], "/login")

    async def test_the_sign_in_post_is_exempt_from_the_token_so_a_stale_session_cannot_block_it(self) -> None:
        self.client.cookies.set("session", "expired-session")
        response = await self.login(password="right-password", panel=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ok"])

    async def test_every_script_of_a_served_page_carries_the_nonce_of_its_csp(self) -> None:
        shell = '<html><head><script>window.a=1</script><script src="/static/spa/a.js" async></script></head><body></body></html>'
        with exported_notice_shell(shell):
            response = await self.client.get("/no-such-page", headers={"accept": "text/html"})
        policy = response.headers["content-security-policy"]
        nonce = re.search(r"'nonce-([^']+)'", policy).group(1)
        scripts = re.findall(r"<script\b[^>]*>", response.text)
        self.assertEqual(len(scripts), 2)
        for tag in scripts:
            self.assertIn(f'nonce="{nonce}"', tag)


if __name__ == "__main__":
    unittest.main()
