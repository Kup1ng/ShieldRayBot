"""How the «پشتیبانی» button behaves in the Mini App and in the bot: open tickets, or open a chat link.

Each shop (the platform counts as the main shop) stores its own mode and link in its settings
rows, so a shop's Mini App and bot never read another shop's choice. A link is normalized here and
checked again when it is read, so a hand-edited row can never reach a button as a script URL.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from urllib.parse import parse_qsl, quote, unquote, urlsplit

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.users import set_settings_bulk

MODE_SETTING = "miniapp_support_mode"
URL_SETTING = "miniapp_support_url"
MODE_TICKET = "ticket"
MODE_LINK = "link"
MODES = (MODE_TICKET, MODE_LINK)
URL_MAX = 300

_TELEGRAM_HOSTS = frozenset({"t.me", "telegram.me", "telegram.dog"})
_USERNAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{4,31}")
_START_PARAM = re.compile(r"[A-Za-z0-9_-]{1,64}")
_HOSTNAME = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}")
_PATH_SAFE = "/%:@!$&'()*+,;=-._~"
_QUERY_SAFE = "=&%:@!$'()*+,;/?-._~"

NEED_LINK = "برای حالت «لینک» یک لینک معتبر وارد کنید"
BAD_LINK = "لینک پشتیبانی معتبر نیست؛ آیدی تلگرام (@name)، لینک t.me یا یک آدرس https وارد کنید"
BAD_MODE = "حالت پشتیبانی را از «تیکت» یا «لینک» انتخاب کنید"
TICKETS_OFF = "پشتیبانی این فروشگاه از راه لینک است؛ از دکمهٔ «پشتیبانی» استفاده کنید"
LONG_LINK = f"لینک پشتیبانی حداکثر {URL_MAX} کاراکتر است"


def _telegram_link(name: str, start: str | None = None) -> str:
    if not _USERNAME.fullmatch(name):
        raise ValueError(BAD_LINK)
    if start is None:
        return f"https://t.me/{name}"
    if not _START_PARAM.fullmatch(start):
        raise ValueError(BAD_LINK)
    return f"https://t.me/{name}?start={start}"


def _from_tg_scheme(parts) -> str:
    """Only ``tg://resolve?domain=<name>`` is a chat link; every other tg:// action is refused."""
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    if parts.netloc.lower() != "resolve" or parts.path not in ("", "/") or set(query) - {"domain", "start"}:
        raise ValueError(BAD_LINK)
    return _telegram_link(query.get("domain", ""), query.get("start"))


def _from_telegram_host(parts) -> str:
    segments = [segment for segment in parts.path.split("/") if segment]
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    if len(segments) != 1 or set(query) - {"start"}:
        raise ValueError(BAD_LINK)
    return _telegram_link(unquote(segments[0]), query.get("start"))


def _from_https(parts) -> str:
    host = (parts.hostname or "").lower()
    if parts.username is not None or parts.password is not None or not _HOSTNAME.fullmatch(host):
        raise ValueError(BAD_LINK)
    try:
        port = parts.port
    except ValueError:
        raise ValueError(BAD_LINK) from None
    if host in _TELEGRAM_HOSTS:
        if port not in (None, 443):
            raise ValueError(BAD_LINK)
        return _from_telegram_host(parts)
    netloc = host if port in (None, 443) else f"{host}:{port}"
    # Rebuild from the parsed parts so the stored value carries nothing the parser skipped.
    path = quote(parts.path, safe="/%:@!$&'()*+,;=-._~")
    query = f"?{quote(parts.query, safe='=&%:@!$\'()*+,;/?-._~')}" if parts.query else ""
    return f"https://{netloc}{path}{query}"


def normalize_support_url(value: str | None) -> str:
    """The chat link to store: ``https://t.me/<name>`` for Telegram forms, else a clean https URL.

    Accepts ``@name``, ``t.me/name``, ``https://t.me/name`` and ``tg://resolve?domain=name``, and
    any other ``https://`` address. An empty value stays empty; everything else raises ``ValueError``.
    """
    text = (value or "").strip()
    if not text:
        return ""
    if len(text) > URL_MAX:
        raise ValueError(LONG_LINK)
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in text):
        raise ValueError(BAD_LINK)
    if text.startswith("@"):
        return _telegram_link(text[1:])
    lowered = text.lower()
    if lowered.startswith(("t.me/", "telegram.me/", "telegram.dog/")):
        text = f"https://{text}"
    try:
        parts = urlsplit(text)
    except ValueError:
        raise ValueError(BAD_LINK) from None
    if parts.fragment:
        raise ValueError(BAD_LINK)
    scheme = parts.scheme.lower()
    if scheme == "tg":
        return _from_tg_scheme(parts)
    if scheme == "https":
        return _from_https(parts)
    raise ValueError(BAD_LINK)


def normalize_support_choice(mode: str | None, url: str | None) -> tuple[str, str]:
    """The (mode, url) pair to store. Link mode needs a valid link; ticket mode keeps a valid one for later."""
    chosen = (mode or MODE_TICKET).strip().lower()
    if chosen not in MODES:
        raise ValueError(BAD_MODE)
    if chosen == MODE_LINK:
        link = normalize_support_url(url)
        if not link:
            raise ValueError(NEED_LINK)
        return chosen, link
    try:
        return chosen, normalize_support_url(url)
    except ValueError:
        return chosen, ""


def stored_support_choice(ui: Mapping[str, str]) -> tuple[str, str]:
    """The saved pair as the settings hold it, forgiving a bad row: anything unusable means ticket mode."""
    try:
        mode, url = normalize_support_choice(ui.get(MODE_SETTING), ui.get(URL_SETTING))
    except ValueError:
        return MODE_TICKET, ""
    return mode, url


def takes_tickets(ui: Mapping[str, str]) -> bool:
    """Whether this shop's support desk (bot and Mini App) takes tickets; in link mode the chat link replaces them."""
    return stored_support_choice(ui)[0] == MODE_TICKET


def direct_support_url(ui: Mapping[str, str]) -> str:
    """The chat link the bot's support button opens; empty in ticket mode, where tickets stay as they are."""
    mode, url = stored_support_choice(ui)
    return url if mode == MODE_LINK else ""


def support_payload(ui: Mapping[str, str]) -> dict[str, str]:
    """What the Mini App needs: ``support_url`` is set only in link mode."""
    mode, url = stored_support_choice(ui)
    return {"support_mode": mode, "support_url": url if mode == MODE_LINK else ""}


async def save_support_choice(session: AsyncSession, *, shop_id: int | None, mode: str | None, url: str | None) -> None:
    """Validate and store one shop's choice (``None`` = the platform); nothing is written on a refusal."""
    chosen, link = normalize_support_choice(mode, url)
    await set_settings_bulk(session, {MODE_SETTING: chosen, URL_SETTING: link}, reseller_id=shop_id)


def support_extra(ui: Mapping[str, str]) -> dict[str, str | int]:
    """The panel form's current values: the saved mode, the saved link and the link length limit."""
    mode, url = stored_support_choice(ui)
    return {"support_mode": mode, "support_url": url, "support_url_max": URL_MAX}
