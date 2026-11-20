"""Page and modal headers carry only their title: no caption or path line under it (DESIGN_SYSTEM.md §3, §7)."""

from __future__ import annotations

import unittest

from jinja2 import TemplateRuntimeError

from tests.test_marketing_nav import OWNER, _page
from tests.test_page_header import ENV


def render(body: str) -> str:
    return ENV.from_string('{% from "macros.html" import page_header, modal_title %}' + body).render()


class HeaderTitleTests(unittest.TestCase):
    def test_page_header_takes_no_subtitle(self) -> None:
        self.assertIn("هویت ربات", render("{{ page_header('bot', 'هویت ربات', back='/settings') }}"))
        with self.assertRaises((TypeError, TemplateRuntimeError)):
            render("{{ page_header('bot', 'هویت ربات', back='/settings', subtitle='مسیر') }}")

    def test_modal_title_takes_no_caption(self) -> None:
        self.assertIn(">تیکت</h2>", render("{{ modal_title('tickets', 'تیکت') }}"))
        with self.assertRaises((TypeError, TemplateRuntimeError)):
            render("{{ modal_title('tickets', 'تیکت', caption='موضوع') }}")

    def test_a_detail_page_header_is_its_title_and_way_back_only(self) -> None:
        html = render("{{ page_header('bot', 'هویت ربات', back='/settings', back_label='تنظیمات ربات') }}")
        self.assertNotIn("page-head-sub", html)
        self.assertNotIn(" · ", html)

    def test_a_marketing_page_has_no_path_line(self) -> None:
        html = _page("marketing.html", "/marketing", OWNER)
        head = html.split('class="page-head', 1)[1].split("</h1>", 1)[0]
        self.assertNotIn("بازاریابی ·", head)


if __name__ == "__main__":
    unittest.main()
