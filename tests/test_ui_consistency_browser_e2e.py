"""REAL browser E2E for a panel-wide layout rule, against the shipped stylesheets.

- A custom select sits where a plain field does, so fields side by side line up.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests.test_delete_reason_browser_e2e import _launch

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "web" / "static"
SHEETS = ("panel.css", "list-inputs.css", "panel-nav-modes.css", "panel-ds.css")
PAGE = """<!doctype html><html lang="fa" dir="rtl" data-theme="dark"><head><meta charset="utf-8" />{links}</head>
<body><main class="main ds" id="main"><div class="main-body">
<div class="settings-grid">
  <label class="form-field">سقف<input id="plain" /></label>
  <label class="form-field">روش<div class="ui-select" id="custom"><button type="button" class="ui-select-toggle">فوری</button></div></label>
</div>
</div></main></body></html>"""


class UiConsistencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:  # optional dependency in some environments
            raise unittest.SkipTest(f"playwright not installed: {exc}") from exc
        links = "".join(f'<link rel="stylesheet" href="{(STATIC / name).as_uri()}" />' for name in SHEETS)
        with tempfile.TemporaryDirectory() as tmp:
            page_file = Path(tmp) / "page.html"
            page_file.write_text(PAGE.format(links=links), encoding="utf-8")
            with sync_playwright() as playwright:
                browser = _launch(playwright)
                try:
                    page = browser.new_page(viewport={"width": 1280, "height": 900})
                    page.goto(page_file.as_uri())
                    cls.found = page.evaluate(
                        """() => {
                          const r = (id) => document.getElementById(id).getBoundingClientRect();
                          return {
                            fieldTops: [r('plain').top, r('custom').top],
                          };
                        }"""
                    )
                finally:
                    browser.close()

    def test_a_custom_select_lines_up_with_a_plain_field(self) -> None:
        plain, custom = self.found["fieldTops"]
        self.assertAlmostEqual(plain, custom, delta=0.5)


if __name__ == "__main__":
    unittest.main()
