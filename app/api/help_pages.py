"""The public help guide: the exported React pages served at /help/ and /help/<topic>/.

The guide needs no login (a shop owner reads it before the first sign-in), so these routes carry no
auth dependency. The pages come from the same export as the panel (``spa_response``), which keeps
the CSP nonce and security headers; an unbuilt export answers 503 like every other page. Only the
topics of ``docs/guide/topics.json`` exist, so any other slug is a 404.
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse

from app.api.spa_pages import spa_response
from app.services.guide_catalog import TOPICS

HELP_HOME_PAGE = "help"
HELP_PAGE_PREFIX = "help/"


def help_slugs() -> frozenset[str]:
    return frozenset(meta["slug"] for meta in TOPICS.values())


def register_help_pages(app: FastAPI) -> None:
    @app.get("/help", include_in_schema=False)
    async def help_redirect() -> RedirectResponse:
        return RedirectResponse("/help/", status_code=307)

    @app.get("/help/", include_in_schema=False)
    async def help_home() -> HTMLResponse:
        return spa_response(HELP_HOME_PAGE)

    @app.get("/help/{slug}/", include_in_schema=False)
    async def help_topic(slug: str) -> HTMLResponse:
        if slug not in help_slugs():
            raise HTTPException(404)
        return spa_response(f"{HELP_PAGE_PREFIX}{slug}")
