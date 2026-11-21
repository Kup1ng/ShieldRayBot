"""Guide catalog + built static help site."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class GuideCatalogTests(unittest.TestCase):
    def test_topics_have_required_fields(self):
        from app.services.guide_catalog import NAV_ORDER, TOPICS, topic

        self.assertEqual(set(NAV_ORDER), set(TOPICS))
        for tid in NAV_ORDER:
            t = topic(tid)
            assert t is not None
            self.assertTrue(t["title"])
            self.assertTrue(t["summary"])
            self.assertTrue(t["slug"])
            self.assertTrue(t["nav_group"])

    def test_help_href_default_and_external(self):
        from app.services import guide_catalog as gc

        gc.panel_help_payload.cache_clear()
        href = gc.help_href("plans")
        self.assertTrue(href.startswith("/help/plans"))

    def test_built_guide_present(self):
        guide = ROOT / "app" / "web" / "static" / "guide"
        self.assertTrue((guide / "index.html").is_file())
        self.assertTrue((guide / "plans" / "index.html").is_file())
        self.assertTrue((guide / "search-index.json").is_file())
        self.assertTrue((guide / "catalog.json").is_file())
        html = (guide / "plans" / "index.html").read_text(encoding="utf-8")
        self.assertIn("پلن‌ها", html)
        self.assertIn("guide-search", html)
        self.assertIn("guide-nav-group-title", html)
        self.assertIn("guide-pager-btn", html)
        self.assertIn("guide-hero-icon", html)
        self.assertIn("guide-nav-group--bot", html)
        self.assertIn("guide-nav-group--pg", html)
        css = (guide / "guide.css").read_text(encoding="utf-8")
        self.assertIn("--bot-line", css)
        self.assertIn("--pg-line", css)
        self.assertIn(".guide-hero--bot", css)
        self.assertIn(".guide-hero--pg", css)
        # Safe header/footer insets match web panel tokens
        self.assertIn("--safe-top-extra", css)
        self.assertIn("--bottom-inset", css)
        self.assertIn("--page-title-gap", css)
        self.assertIn("--foot-gap", css)
        self.assertIn(
            "--safe-top: calc(env(safe-area-inset-top, 0px) + var(--safe-top-extra));",
            css,
        )
        self.assertIn("padding-bottom: var(--bottom-inset);", css)
        self.assertIn(
            "padding: var(--page-title-gap) var(--space-2) calc(var(--page-title-gap) + var(--bottom-inset));",
            css,
        )
        self.assertIn('class="guide-callout guide-callout--error"', html)
        self.assertNotIn("&lt;div", html)
        self.assertNotIn("{% for", html)

    def test_tables_are_scroll_wrapped(self):
        guide = ROOT / "app" / "web" / "static" / "guide"
        roles = (guide / "roles" / "index.html").read_text(encoding="utf-8")
        self.assertIn("guide-table-wrap", roles)
        self.assertIn("<table>", roles)
        css = (guide / "guide.css").read_text(encoding="utf-8")
        self.assertIn(".guide-table-wrap", css)
        self.assertIn("overflow: auto", css)
        self.assertNotIn("position: sticky;\n  right: 0;", css)
        js = (guide / "guide.js").read_text(encoding="utf-8")
        self.assertIn("resolveGuideHref", js)
        self.assertIn("guide-table-wrap", js)

    def test_search_index_hrefs_are_guide_root_relative(self):
        import json

        guide = ROOT / "app" / "web" / "static" / "guide"
        items = json.loads((guide / "search-index.json").read_text(encoding="utf-8"))
        self.assertGreater(len(items), 5)
        for it in items:
            href = it["href"]
            self.assertFalse(href.startswith("../"), msg=href)
            self.assertFalse(href.startswith("/"), msg=href)
            self.assertTrue(
                href.endswith("/index.html") or href.endswith("index.html"),
                msg=href,
            )
            slug = href.split("/")[0]
            self.assertTrue((guide / slug / "index.html").is_file(), msg=href)
        js = (guide / "guide.js").read_text(encoding="utf-8")
        self.assertIn("resolveGuideHref(h.href)", js)
        self.assertIn("guideRoot +", js)

    def test_help_mounted_in_app_factory(self):
        src = (ROOT / "app" / "api" / "app.py").read_text(encoding="utf-8")
        self.assertIn('"/help"', src)
        self.assertIn("help_docs", src)
        self.assertIn("path.startswith(\"/help\")", src)

if __name__ == "__main__":
    unittest.main()


class GuideCoverageTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[1]

    def test_every_topic_has_a_source_page_a_built_page_and_a_nav_slot(self):
        from app.services.guide_catalog import NAV_ORDER, TOPICS

        for topic_id, meta in TOPICS.items():
            with self.subTest(topic=topic_id):
                self.assertTrue((self.ROOT / "docs/guide/pages" / f"{meta['slug']}.md").is_file())
                self.assertTrue((self.ROOT / "app/web/static/guide" / meta["slug"] / "index.html").is_file())
                self.assertIn(topic_id, NAV_ORDER)
