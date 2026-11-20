"""List fields render editable controls without changing names or stored values."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

import pytest
from jinja2 import ChoiceLoader, DictLoader, Environment, FileSystemLoader, select_autoescape

from app.services.setup_wizard import parse_admin_ids


class RenderedControls(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__()
        self.inputs: list[dict[str, str | None]] = []
        self.tags: list[str] = []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)
        if tag == "input":
            self.inputs.append(dict(attrs))


@pytest.fixture
def template_env() -> Environment:
    return Environment(
        loader=ChoiceLoader([
            DictLoader({"base.html": "{% block content %}{% endblock %}{% block auth %}{% endblock %}"}),
            FileSystemLoader(str(Path(__file__).resolve().parents[1] / "app/web/templates")),
        ]),
        autoescape=select_autoescape(),
    )


@pytest.mark.parametrize(("name", "required"), [("ADMIN_IDS", True), ("bot_admin_ids", False)])
def test_admin_lists_keep_their_existing_form_contract(template_env: Environment, name: str, required: bool) -> None:
    macro = template_env.get_template("_list_input.html").module.list_input
    stored = "123456789,9223372036854775807"
    control = RenderedControls(str(macro(name, "آیدی ادمین‌ها", stored, kind="telegram", required=required))).inputs[0]
    assert control["name"] == name
    assert control["value"] == stored
    assert control["data-list-editor"] == "telegram"
    assert control["data-normalize-digits"] == "0"
    assert ("required" in control) == required
    assert parse_admin_ids(control["value"] or "") == [123456789, 9223372036854775807]


def test_setup_admin_ids_render_an_editable_required_list(template_env: Environment) -> None:
    html = template_env.get_template("setup.html").render(values={"ADMIN_IDS": "123,456"}, show_done=False)
    control = next(item for item in RenderedControls(html).inputs if item.get("name") == "admin_ids")
    assert control["data-list-editor"] == "telegram"
    assert control["value"] == "123,456"
    assert "required" in control


def test_hostile_list_values_and_labels_remain_escaped(template_env: Environment) -> None:
    macro = template_env.get_template("_list_input.html").module.list_input
    hostile = '<img src=x onerror="alert(1)">'
    rendered = RenderedControls(str(macro("address", hostile, hostile, help=hostile, placeholder=hostile)))
    assert "img" not in rendered.tags
    assert rendered.inputs[0]["value"] == hostile
    assert rendered.inputs[0]["aria-label"] == hostile
    assert rendered.inputs[0]["placeholder"] == hostile


