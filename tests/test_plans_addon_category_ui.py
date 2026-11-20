"""Plans UI polish: deleted template warn, category placement, gift expire width, addon category."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PlansAddonCategoryUiTests(unittest.TestCase):

    def test_model_and_migration_have_pack_category(self):
        models = (ROOT / "app/db/models.py").read_text(encoding="utf-8")
        self.assertIn("class ServiceAddonPack", models)
        pack_block = models.split("class ServiceAddonPack", 1)[1].split(
            "class Order", 1
        )[0]
        self.assertIn("category_id", pack_block)
        mig = (
            ROOT / "alembic/versions/0044_service_addon_pack_category.py"
        ).read_text(encoding="utf-8")
        self.assertIn("0043_reseller_plan_is_system", mig)
        self.assertIn("service_addon_packs", mig)

    def test_bot_and_miniapp_filter_by_service_category(self):
        bot = (ROOT / "app/bot/handlers/services.py").read_text(encoding="utf-8")
        self.assertIn("list_packs_for_service", bot)
        mini = (ROOT / "app/api/miniapp_pages.py").read_text(encoding="utf-8")
        self.assertIn("list_packs_for_service", mini)
        self.assertIn("pack_matches_service", mini)
        res = (ROOT / "app/bot/handlers/reseller.py").read_text(encoding="utf-8")
        self.assertIn("category_id=sub_cat", res)


if __name__ == "__main__":
    unittest.main()
