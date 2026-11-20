"""v4.1.0 — plans modal: dynamic kind options by audience (ui-select rebuild)."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PlansModalDynamicKindTests(unittest.TestCase):

    def test_panel_js_watches_all_select_option_mutations(self):
        js = (ROOT / "app/web/static/panel.js").read_text(encoding="utf-8")
        # Must rebuild ui-select for every enhanced select, not only settings forms
        self.assertIn("Always rebuild custom menu when <option> list is rewritten", js)
        idx = js.find("function enhanceSelect")
        self.assertGreaterEqual(idx, 0)
        # enhanceSelect grew past a fixed window; read up to the next top-level function.
        end = js.find("\n    function ", idx + 1)
        block = js[idx : end if end != -1 else len(js)]
        self.assertIn("MutationObserver", block)
        # Old gated watch must be gone
        self.assertNotIn(
            "sel.closest('.settings-form, form[data-ui-select-watch], [data-ui-select-watch]')",
            block,
        )


class VersionTests(unittest.TestCase):
    def test_version(self):
        from app.version import __version__
        from app.services.updates import is_same_or_newer

        self.assertTrue(is_same_or_newer(__version__, "0.1.0"))
        self.assertEqual((ROOT / "VERSION").read_text(encoding="utf-8").strip(), __version__)


if __name__ == "__main__":
    unittest.main()
