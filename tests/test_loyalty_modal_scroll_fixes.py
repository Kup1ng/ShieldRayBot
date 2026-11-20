"""Modal scroll lock and modal layout polish."""

from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CSS = ROOT / "app/web/static/panel.css"
JS = ROOT / "app/web/static/panel.js"


class ModalScrollLockTests(unittest.TestCase):
    def test_locks_main_scroll_containers(self):
        css = CSS.read_text(encoding="utf-8")
        self.assertIn("body.modal-open .main,", css)
        self.assertIn("body.modal-open .side {", css)
        self.assertIn("overflow: hidden !important;", css)
        self.assertIn("overscroll-behavior: contain;", css)


    def test_js_lock_helpers_exist(self):
        js = JS.read_text(encoding="utf-8")
        self.assertIn("function lockPageScroll", js)
        self.assertIn("function unlockPageScroll", js)
        self.assertIn("installModalScrollGuards", js)
        # <html> is never flagged/locked — that froze iOS Safari's toolbar.
        self.assertNotIn("documentElement.classList.add('modal-open')", js)
        self.assertIn("document.body.classList.add('modal-open')", js)
        self.assertIn("Always-on guards", js)
        self.assertIn("Prefer the inner scroll shell", js)
        self.assertIn("isModalInteriorScroller", js)


class ModalLayoutPolishTests(unittest.TestCase):
    def test_modal_title_macro_and_css(self):
        macros = (ROOT / "app/web/templates/macros.html").read_text(encoding="utf-8")
        self.assertIn("{% macro modal_title(", macros)
        self.assertIn('class="modal-title"', macros)
        css = CSS.read_text(encoding="utf-8")
        self.assertIn(".modal-title {", css)

    def test_desktop_modal_grids_cap_at_two_columns(self):
        css = CSS.read_text(encoding="utf-8")
        self.assertIn("@media (min-width: 641px)", css)
        self.assertIn(
            ".ui-modal-panel .form-row,\n  .ui-modal-panel .pay-dest-fields {",
            css,
        )
        # Two-col lock (never auto-fit into a third track inside modals)
        self.assertIn(
            "grid-template-columns: repeat(2, minmax(0, 1fr));",
            css,
        )


if __name__ == "__main__":
    unittest.main()
