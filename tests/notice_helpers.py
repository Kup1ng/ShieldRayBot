"""Shared pieces for the tests of the public notice page (``app/api/notice_page.py``)."""

from __future__ import annotations

import html
import json
import re
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

from app.api import spa_pages
from app.api.notice_page import NOTICE_META_NAME, NOTICE_PAGE

SHELL = '<!DOCTYPE html><html lang="fa"><head><meta charSet="utf-8"/><title>x</title></head><body>status-shell</body></html>'
_META = re.compile(rf'<meta name="{NOTICE_META_NAME}" content="([^"]*)"/>')


@contextmanager
def exported_notice_shell(shell: str = SHELL) -> Iterator[Path]:
    """Point the SPA loader at a temporary export holding only the ``status`` page."""
    with tempfile.TemporaryDirectory() as directory:
        page = Path(directory) / NOTICE_PAGE
        page.mkdir()
        (page / "index.html").write_text(shell, encoding="utf-8")
        spa_pages._cache.clear()
        with patch.object(spa_pages, "SPA_DIR", Path(directory)):
            try:
                yield Path(directory)
            finally:
                spa_pages._cache.clear()


def notice_payload(page_html: str) -> dict[str, Any]:
    """The notice the page carries, read back the way the browser reads it."""
    found = _META.findall(page_html)
    assert len(found) == 1, f"expected exactly one notice meta tag, found {len(found)}"
    return json.loads(html.unescape(found[0]))
