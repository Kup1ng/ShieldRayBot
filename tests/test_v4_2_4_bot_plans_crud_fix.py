"""v4.2.5 — bot plans CRUD: plan detail escaping and Persian digit parsing."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADMIN = (ROOT / "app/bot/handlers/admin.py").read_text(encoding="utf-8")
TG_UTILS = (ROOT / "app/bot/tg_utils.py").read_text(encoding="utf-8")


class PlansCrudFixTests(unittest.TestCase):
    def test_user_plan_detail_escapes_html(self):
        detail = ADMIN[ADMIN.find("async def _plan_detail_text") : ADMIN.find("def _plan_detail_keyboard")]
        self.assertIn("html.escape(p.name)", detail)

    def test_persian_digit_parser(self):
        self.assertIn("def parse_bot_int", TG_UTILS)
        self.assertIn("from app.services.numbers import", TG_UTILS)
        from app.bot.tg_utils import parse_bot_float, parse_bot_int

        self.assertEqual(parse_bot_int("۱۲۰۰۰"), 12000)
        self.assertEqual(parse_bot_int("۳۰"), 30)
        self.assertEqual(parse_bot_int("١٢٣"), 123)
        self.assertAlmostEqual(parse_bot_float("۱٫۵"), 1.5)


class VersionTests(unittest.TestCase):
    def test_version(self):
        from app.version import __version__
        from app.services.updates import is_same_or_newer

        self.assertTrue(is_same_or_newer(__version__, "0.1.0"))
        self.assertEqual((ROOT / "VERSION").read_text(encoding="utf-8").strip(), __version__)


if __name__ == "__main__":
    unittest.main()
