"""In-panel help catalog — short summaries + links into /help (or DOCS_BASE_URL).

The topic list and the navigation order live in ``docs/guide/topics.json``. This module and the
React guide pages (``frontend/src/help``, read at build time) load that one file, so panel links and
the pages they open cannot drift apart. The Markdown of each topic is ``docs/guide/pages/<id>.md``.

Keep summaries short (1–2 sentences). Full teaching lives in Markdown under docs/guide/.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

GUIDE_DIR = Path(__file__).resolve().parents[2] / "docs" / "guide"
CATALOG_FILE = GUIDE_DIR / "topics.json"
PAGES_DIR = GUIDE_DIR / "pages"

# Roles that may see a topic in docs nav / filters.
# Panel "?" icons still show for whoever can open that page.
ROLE_ALL = ("owner", "admin", "reseller")

_REQUIRED_FIELDS = ("title", "summary", "slug", "panel", "roles", "nav_group", "icon", "aliases")


def load_catalog(path: Path = CATALOG_FILE) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """The topics by id and the navigation order from ``topics.json``; a malformed file raises ``ValueError``."""
    data = json.loads(path.read_text(encoding="utf-8"))
    topics: dict[str, dict[str, Any]] = data["topics"]
    nav_order: list[str] = data["nav_order"]
    for topic_id in nav_order:
        if topic_id not in topics:
            raise ValueError(f"guide nav_order lists {topic_id!r}, which has no topic")
    for topic_id, meta in topics.items():
        absent = [name for name in _REQUIRED_FIELDS if name not in meta]
        if absent:
            raise ValueError(f"guide topic {topic_id!r} lacks {', '.join(absent)}")
        unknown = [role for role in meta["roles"] if role not in ROLE_ALL]
        if unknown:
            raise ValueError(f"guide topic {topic_id!r} has unknown roles {unknown}")
    return topics, nav_order


TOPICS, NAV_ORDER = load_catalog()


def topic(topic_id: str) -> dict[str, Any] | None:
    raw = TOPICS.get((topic_id or "").strip())
    if not raw:
        return None
    return {"id": topic_id, **raw}


def nav_topics() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for tid in NAV_ORDER:
        t = topic(tid)
        if t:
            out.append(t)
    return out


def docs_base_url() -> str:
    """Public docs origin when set; otherwise same-origin /help."""
    try:
        from app.config import get_settings

        base = (get_settings().docs_base_url or "").strip().rstrip("/")
        return base
    except Exception:
        return ""


def help_href(topic_id: str) -> str:
    """Absolute-or-relative URL to a guide page for panel links."""
    t = topic(topic_id)
    if not t:
        return "/help/"
    slug = t["slug"]
    base = docs_base_url()
    if base:
        return f"{base}/{slug}/"
    return f"/help/{slug}/"


@lru_cache(maxsize=1)
def panel_help_payload() -> dict[str, dict[str, str]]:
    """Compact map for templates/JS: id → title, summary, href."""
    out: dict[str, dict[str, str]] = {}
    for tid in TOPICS:
        t = topic(tid)
        if not t:
            continue
        out[tid] = {
            "title": t["title"],
            "summary": t["summary"],
            "href": help_href(tid),
        }
    return out
