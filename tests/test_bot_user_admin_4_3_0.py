"""Bot user admin (web + telegram) — wallet & services (v4.3.0)."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch


class BotUserAdminServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_credit_rejects_non_positive(self):
        from app.services.bot_user_admin import admin_credit_user_wallet

        with self.assertRaises(ValueError):
            await admin_credit_user_wallet(
                AsyncMock(), MagicMock(), 0, actor="a"
            )

    async def test_credit_calls_wallet(self):
        from app.services.bot_user_admin import admin_credit_user_wallet

        user = MagicMock(id=3, wallet_balance=1000)
        with patch(
            "app.services.bot_user_admin.credit_wallet",
            AsyncMock(return_value=user),
        ) as credit:
            out = await admin_credit_user_wallet(
                AsyncMock(), user, 5000, actor="admin", note="test"
            )
        self.assertIs(out, user)
        credit.assert_awaited()
        args = credit.await_args
        self.assertEqual(args.args[2], 5000)
        self.assertIn("شارژ ادمین", args.args[3])

    async def test_get_owned_service_guards(self):
        from app.services.bot_user_admin import get_owned_service
        from unittest.mock import MagicMock

        session = AsyncMock()
        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        session.execute = AsyncMock(return_value=result)
        with self.assertRaises(ValueError):
            await get_owned_service(session, bot_user_id=1, service_id=9, shop_id=None)

        svc = MagicMock(bot_user_id=2)
        result.scalar_one_or_none.return_value = svc
        session.execute = AsyncMock(return_value=result)
        with self.assertRaises(ValueError):
            await get_owned_service(session, bot_user_id=1, service_id=9, shop_id=None)

    def test_get_owned_service_eager_loads_plan(self):
        """Regression: session.get without selectinload → MissingGreenlet on svc.plan
        when rendering Telegram service cards after commit (async SQLAlchemy)."""
        src = Path("app/services/bot_user_admin.py").read_text(encoding="utf-8")
        fn = src.split("async def get_owned_service", 1)[1].split(
            "\nasync def ", 1
        )[0]
        self.assertIn("selectinload(UserService.plan)", fn)
        self.assertNotIn("session.get(UserService", fn)
        self.assertIn("snapshot_telegram_lines", src)
        # Card reads plan without sync lazy-load (MissingGreenlet after commit).
        lines_fn = src.split("def snapshot_telegram_lines", 1)[1].split(
            "\ndef ", 1
        )[0]
        self.assertIn("_snapshot_plan", lines_fn)
        self.assertIn("_snapshot_plan", src)
        helper = src.split("def _snapshot_plan", 1)[1].split("\ndef ", 1)[0]
        self.assertIn('"plan"', helper)
        self.assertIn("_sa_instance_state", helper)


class UserEditUiTests(unittest.TestCase):

    def test_panel_persian_form_validation(self):
        js = Path("app/web/static/panel.js").read_text(encoding="utf-8")
        self.assertIn("setupPanelFormValidation", js)
        self.assertIn("پر کردن این فیلد الزامی است.", js)
        self.assertIn("panelValidateForm", js)
        css = Path("app/web/static/panel.css").read_text(encoding="utf-8")
        self.assertIn(".form-field.is-invalid", css)
        self.assertIn(".field-error", css)


    def test_bot_keyboards_and_handlers(self):
        kb = Path("app/bot/keyboards.py").read_text(encoding="utf-8")
        self.assertIn("adm:users:wcredit:", kb)
        self.assertIn("adm:users:svcs:", kb)
        self.assertIn("admin_user_service_actions", kb)

        admin = Path("app/bot/handlers/admin.py").read_text(encoding="utf-8")
        wallet = Path("app/bot/handlers/admin_wallet_adjust.py").read_text(encoding="utf-8")
        self.assertIn("adm_users_wallet_credit", wallet)
        self.assertIn("adm_users_services", admin)
        self.assertIn("admin_renew_service", admin)
        self.assertIn("admin_extend_service", admin)

    def test_service_module_exists(self):
        src = Path("app/services/bot_user_admin.py").read_text(encoding="utf-8")
        self.assertIn("admin_credit_user_wallet", src)
        self.assertIn("admin_debit_user_wallet", src)
        self.assertIn("admin_adjust_user_wallet", src)
        self.assertIn("list_service_snapshots", src)
        self.assertIn("admin_renew_service", src)
        self.assertIn("MAX_ADMIN_WALLET_CREDIT", src)
        self.assertIn("MAX_ADMIN_WALLET_DEBIT", src)


if __name__ == "__main__":
    unittest.main()
