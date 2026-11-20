"""Money remains numeric in forms and uses comma grouping in web displays."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.services.formatting import format_toman
from app.services.panel_assets import get_panel_asset_cache_key


class RenderedHtml(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__()
        self.inputs: list[dict[str, str | None]] = []
        self.scripts: list[str] = []
        self.text: list[str] = []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "input":
            self.inputs.append(dict(attrs))
        if tag == "script" and dict(attrs).get("src"):
            self.scripts.append(str(dict(attrs)["src"]))

    def handle_data(self, data: str) -> None:
        self.text.append(data)


def test_existing_bot_money_format_is_preserved() -> None:
    assert format_toman(150000) == "\u200f150٬000 تومان"


def test_grouping_scripts_render_urls_for_their_current_content() -> None:
    env = Environment(
        loader=FileSystemLoader(str(Path(__file__).resolve().parents[1] / "app/web/templates")),
        autoescape=select_autoescape(),
    )
    env.globals["template_variable_specs"] = lambda actor: {}
    context = {"staff": {"role": "reseller", "permissions": []}, "app_version": "unchanged-release",
               "request": SimpleNamespace(url=SimpleNamespace(path="/home"), query_params={}),
               "money_inputs_cache_key": get_panel_asset_cache_key("money-inputs.js"),
               "list_inputs_cache_key": get_panel_asset_cache_key("list-inputs.js")}
    rendered = RenderedHtml(env.get_template("base.html").render(context))
    for name in ("money-inputs.js", "list-inputs.js"):
        assert f"/static/{name}?v={get_panel_asset_cache_key(name)}" in rendered.scripts
