"""Mini App: the photos and videos of the connection guides, for the customer's browser.

``/api/mini/guides`` lists each web-uploaded item with a link signed for the Mini App's shop
(``app.services.guide_media_links``); this route serves the file behind such a link. The shop
comes only from the signature, the media id must belong to one of that shop's enabled customer
guides, and the file is read from that shop's own folder. ``FileResponse`` answers HTTP Range
requests (206), so a video can seek without downloading the whole file.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.connection_guides import get_connection_guides, guides_for_audience
from app.services.guide_media import customer_media_file
from app.services.guide_media_links import read_media_link, sign_media_link
from app.services.miniapp_auth import assert_miniapp_feature_enabled
from app.services.users import set_shop_reseller_id

MEDIA_ROUTE = "/api/mini/guide-media"
NOT_FOUND = "فایل پیدا نشد"
# The link stays the same for an hour (see LINK_BUCKET_SEC), so the browser may keep the file that long.
_HEADERS = {
    "Cache-Control": "private, max-age=3600",
    "X-Content-Type-Options": "nosniff",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Content-Disposition": "inline",
}


def guide_media_url(shop_id: int | None, media_id: str) -> str:
    """The same-origin link to one media item of ``shop_id``'s guides (None = platform)."""
    return f"{MEDIA_ROUTE}/{media_id}/{sign_media_link(shop_id, media_id)}"


def register_miniapp_guide_media(app: FastAPI, *, get_db: Callable) -> None:
    @app.get(MEDIA_ROUTE + "/{media_id}/{token}")
    async def mini_guide_media(media_id: str, token: str, session: AsyncSession = Depends(get_db)) -> FileResponse:
        assert_miniapp_feature_enabled()
        # Read settings for the signed scope only, never through a shop context left from elsewhere.
        set_shop_reseller_id(None)
        scope = read_media_link(media_id, token)
        if scope is None:
            raise HTTPException(404, NOT_FOUND)
        guides = guides_for_audience(await get_connection_guides(session, reseller_id=scope.shop_id), "user")
        served = await asyncio.to_thread(customer_media_file, guides, media_id, reseller_id=scope.shop_id)
        if served is None:
            raise HTTPException(404, NOT_FOUND)
        return FileResponse(served.path, media_type=served.content_type, headers=_HEADERS)
