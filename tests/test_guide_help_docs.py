"""Guide catalog: one shared topic file for the panel's links and the React guide pages."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.services import guide_catalog as gc
from app.services.guide_catalog import CATALOG_FILE, NAV_ORDER, PAGES_DIR, ROLE_ALL, TOPICS, load_catalog, topic

FRONT_MATTER_ID = re.compile(r"\A\ufeff?---\r?\n(?:[^\n]*\n)*?id:[ \t]*(\S+)[ \t]*\r?\n")


class GuideCatalogTests(unittest.TestCase):
    def test_topics_have_required_fields(self):
        self.assertEqual(set(NAV_ORDER), set(TOPICS))
        for tid in NAV_ORDER:
            t = topic(tid)
            assert t is not None
            self.assertTrue(t["title"])
            self.assertTrue(t["summary"])
            self.assertTrue(t["slug"])
            self.assertTrue(t["nav_group"])

    def test_the_catalog_is_the_shared_json_file(self):
        shared = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
        self.assertEqual(TOPICS, shared["topics"])
        self.assertEqual(NAV_ORDER, shared["nav_order"])

    def test_every_role_is_a_known_role_and_slugs_are_unique(self):
        for tid, meta in TOPICS.items():
            with self.subTest(topic=tid):
                self.assertTrue(meta["roles"])
                self.assertTrue(set(meta["roles"]) <= set(ROLE_ALL))
        slugs = [meta["slug"] for meta in TOPICS.values()]
        self.assertEqual(len(slugs), len(set(slugs)))

    def test_a_nav_entry_without_a_topic_is_refused(self):
        broken = {"nav_order": ["ghost"], "topics": {}}
        with self.assertRaises(ValueError):
            self._load(broken)

    def test_an_unknown_role_is_refused(self):
        meta = {**TOPICS["start"], "roles": ["owner", "stranger"]}
        with self.assertRaises(ValueError):
            self._load({"nav_order": ["start"], "topics": {"start": meta}})

    def test_a_topic_missing_a_field_is_refused(self):
        meta = {key: value for key, value in TOPICS["start"].items() if key != "summary"}
        with self.assertRaises(ValueError):
            self._load({"nav_order": ["start"], "topics": {"start": meta}})

    def _load(self, data: dict) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "topics.json"
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            load_catalog(path)


class GuideHrefTests(unittest.TestCase):
    def setUp(self):
        gc.panel_help_payload.cache_clear()
        self.addCleanup(gc.panel_help_payload.cache_clear)

    def test_help_href_defaults_to_the_same_origin_guide(self):
        with patch("app.config.get_settings", return_value=SimpleNamespace(docs_base_url="")):
            self.assertEqual(gc.help_href("plans"), "/help/plans/")
            self.assertEqual(gc.help_href("unknown-topic"), "/help/")

    def test_help_href_follows_a_docs_domain_when_set(self):
        with patch("app.config.get_settings", return_value=SimpleNamespace(docs_base_url=" https://docs.example.com/ ")):
            self.assertEqual(gc.help_href("plans"), "https://docs.example.com/plans/")

    def test_panel_help_payload_gives_title_summary_and_href_per_topic(self):
        with patch("app.config.get_settings", return_value=SimpleNamespace(docs_base_url="")):
            payload = gc.panel_help_payload()
        self.assertEqual(set(payload), set(TOPICS))
        self.assertEqual(
            payload["plans"],
            {"title": TOPICS["plans"]["title"], "summary": TOPICS["plans"]["summary"], "href": "/help/plans/"},
        )


class GuidePagesTests(unittest.TestCase):
    def test_every_topic_has_a_markdown_page_named_after_its_id(self):
        for tid in TOPICS:
            with self.subTest(topic=tid):
                self.assertTrue((PAGES_DIR / f"{tid}.md").is_file())

    def test_the_front_matter_id_matches_the_file_name(self):
        for path in sorted(PAGES_DIR.glob("*.md")):
            with self.subTest(page=path.name):
                found = FRONT_MATTER_ID.search(path.read_text(encoding="utf-8"))
                self.assertIsNotNone(found)
                self.assertEqual(found.group(1), path.stem)

    def test_the_guide_home_page_exists_and_no_page_is_orphaned(self):
        names = {path.stem for path in PAGES_DIR.glob("*.md")}
        self.assertIn("index", names)
        self.assertEqual(names - {"index"}, set(TOPICS))

    def test_internal_links_point_at_real_topics(self):
        link = re.compile(r"\]\((?:\.\./|/help/)([a-z0-9-]+)/(?:index\.html)?(?:#[^)]*)?\)")
        for path in sorted(PAGES_DIR.glob("*.md")):
            for slug in link.findall(path.read_text(encoding="utf-8")):
                with self.subTest(page=path.name, slug=slug):
                    self.assertIn(slug, {meta["slug"] for meta in TOPICS.values()})


if __name__ == "__main__":
    unittest.main()
