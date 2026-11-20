"""Every page a user card can be opened from returns to a panel path."""

from __future__ import annotations

import unittest


class UserCardPageTests(unittest.TestCase):
    def test_every_card_page_returns_to_a_panel_path(self) -> None:
        from app.services.user_card import USER_CARD_PAGES, user_card_page

        for key, path in USER_CARD_PAGES.items():
            self.assertTrue(path.startswith("/") and not path.startswith("//"), key)
            self.assertEqual(user_card_page(key), key)
        self.assertEqual(user_card_page("//evil.example"), "users")
        self.assertEqual(user_card_page(None), "users")


if __name__ == "__main__":
    unittest.main()
