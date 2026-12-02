"""The update page's changelog: each note splits into its topic tag, its text and the PR numbers at its end."""

from __future__ import annotations

import unittest

from app.services import release_notes
from app.services.release_notes import split_release_note


class SplitReleaseNoteTests(unittest.TestCase):
    def test_topic_text_and_pr_numbers_are_split(self) -> None:
        item = split_release_note("ربات: ویرایش متن پیام‌ها (#1465، #1471)")
        self.assertEqual(item, {"topic": "ربات", "text": "ویرایش متن پیام‌ها", "refs": ["#1465", "#1471"], "tone": "topic"})

    def test_a_note_without_topic_or_numbers_stays_whole(self) -> None:
        item = split_release_note("ریستور commit 0e76d630")
        self.assertEqual(item, {"topic": "", "text": "ریستور commit 0e76d630", "refs": [], "tone": "topic"})

    def test_brackets_in_the_middle_are_kept_in_the_text(self) -> None:
        item = split_release_note("ریستور: commit 0659eee (dev پیش از #1492 تا #1503)")
        self.assertEqual(item["refs"], [])
        self.assertIn("(dev پیش از #1492 تا #1503)", item["text"])

    def test_fix_and_security_topics_have_their_own_tone(self) -> None:
        self.assertEqual(split_release_note("رفع اشکال: x")["tone"], "fix")
        self.assertEqual(split_release_note("امنیت: x")["tone"], "security")


class ChangelogItemsTests(unittest.TestCase):
    def test_every_block_carries_its_parsed_items_and_the_page_its_total(self) -> None:
        notes = {"99.0.2": ["رفع اشکال: a (#1)", "b"], "99.0.1": ["امنیت: c"]}
        page = release_notes.changelog_for_update_page(local="99.0.0", remote="99.0.2", remote_notes=notes)
        self.assertEqual([block["version"] for block in page["blocks"]], ["99.0.2", "99.0.1"])
        self.assertEqual(page["total"], 3)
        self.assertEqual(page["blocks"][0]["items"][0], {"topic": "رفع اشکال", "text": "a", "refs": ["#1"], "tone": "fix"})
        self.assertEqual(page["blocks"][1]["items"][0]["tone"], "security")


if __name__ == "__main__":
    unittest.main()
