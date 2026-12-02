"""The public notice page: the exported React page ``status`` plus the data it shows.

Error pages, the setup gate and the payment-return pages all end here. The notice is written into
the page's ``<head>`` as ``<meta name="pg-notice" content="…">`` (JSON, attribute-escaped), the same way the
Mini App shell hands over the bot name, so it needs no script of its own and no database. When the
export is missing the answer degrades to plain text with the same status code.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from html import escape
from typing import Any

from fastapi import HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse, Response

from app.api.spa_pages import spa_html
from app.version import __version__

logger = logging.getLogger(__name__)

NOTICE_PAGE = "status"
NOTICE_META_NAME = "pg-notice"
HEAD_OPEN = "<head>"
DEFAULT_BRAND = "ShieldRay"
DEFAULT_FOOTER = "اگر مشکل ادامه داشت، از حساب خارج شوید و دوباره وارد شوید."


@dataclass(frozen=True, slots=True)
class NoticeStep:
    title: str
    body: str = ""
    # A command to copy under this step.
    code: str = ""


@dataclass(frozen=True, slots=True)
class NoticeGuide:
    heading: str = ""
    steps: tuple[NoticeStep, ...] = ()
    note: str = ""


@dataclass(frozen=True, slots=True)
class NoticeLink:
    href: str
    label: str
    # https address a ``tg://`` link falls back to when Telegram does not take over.
    fallback_href: str = ""


@dataclass(frozen=True, slots=True)
class NoticeField:
    name: str
    value: str


@dataclass(frozen=True, slots=True)
class NoticeForm:
    """A POST form to a same-site path (the test gateway's pay button)."""

    action: str
    fields: tuple[NoticeField, ...]
    submit_label: str


@dataclass(frozen=True, slots=True)
class Notice:
    """What the page shows. ``tone`` is an HTTP code (``"404"``) or ``ok`` / ``warn`` / ``pending`` / ``error``."""

    tone: str
    title: str
    message: str = ""
    details: tuple[str, ...] = ()
    ref: str = ""
    guide: NoticeGuide | None = None
    primary: NoticeLink | None = None
    secondary: NoticeLink | None = None
    form: NoticeForm | None = None
    footer: str = ""
    brand: str = ""
    version: str = ""
    document_title: str = ""


def panel_identity() -> tuple[str, str]:
    """The panel's display name and version for the page header (read from files, never the database)."""
    try:
        from app.services.pwa import panel_display_name

        return panel_display_name(), __version__
    except Exception:
        logger.debug("notice page: panel name unavailable", exc_info=True)
        return DEFAULT_BRAND, __version__


def notice_meta(notice: Notice) -> str:
    """The ``<meta>`` tag carrying ``notice``; the JSON is attribute-escaped so no value can leave the attribute."""
    payload: dict[str, Any] = asdict(notice)
    return f'<meta name="{NOTICE_META_NAME}" content="{escape(json.dumps(payload, ensure_ascii=False), quote=True)}"/>'


def plain_notice_text(notice: Notice) -> str:
    return "\n".join(part for part in (notice.title, notice.message, *notice.details) if part)


def notice_response(notice: Notice, *, status_code: int = 200) -> Response:
    """The status page for ``notice`` with ``status_code`` (an exported page is never cached)."""
    try:
        html = spa_html(NOTICE_PAGE)
    except HTTPException:
        # An error page must still answer when the front end was not built.
        return PlainTextResponse(plain_notice_text(notice), status_code=status_code, headers={"Cache-Control": "no-store"})
    response = HTMLResponse(html.replace(HEAD_OPEN, HEAD_OPEN + notice_meta(notice), 1), status_code=status_code)
    response.headers["Cache-Control"] = "no-store"
    return response


def status_response(
    *,
    code: int | str,
    title: str,
    message: str,
    ref: str | None = None,
    primary_href: str = "/home",
    primary_label: str = "بازگشت به داشبورد",
    secondary_href: str = "/logout",
    secondary_label: str = "خروج",
    guide: NoticeGuide | None = None,
    footer: str | None = None,
    http_status: int | None = None,
) -> Response:
    """The branded panel status page (404 / 403 / 500 / setup gate); the HTTP status follows a numeric ``code``.

    An empty ``primary_href`` / ``secondary_href`` leaves that button out.
    """
    tone = str(code)
    brand, version = panel_identity()
    notice = Notice(
        tone=tone,
        title=title,
        message=message,
        ref=ref or "",
        guide=guide,
        primary=NoticeLink(primary_href, primary_label) if primary_href else None,
        secondary=NoticeLink(secondary_href, secondary_label) if secondary_href else None,
        footer=footer or DEFAULT_FOOTER,
        brand=brand,
        version=version,
        document_title=f"{title} · {brand}",
    )
    if http_status is None:
        http_status = int(tone) if tone.isdigit() else 200
    return notice_response(notice, status_code=http_status)
