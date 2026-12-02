"""Mini App: the customer's own Telegram profile photo for the home screen's avatar.

The photo is read with the bot of the Mini App's shop (the platform bot for the main shop) through
``app.services.user_photo``, which caches it per bot for a day; the bot token never reaches the
browser. Only the signed-in person's own photo is served. No photo, or Telegram not answering, is a
204, and the Mini App draws the person's initial instead.
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, FastAPI, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.miniapp_auth import load_mini_user
from app.services.miniapp_shop import mini_scope
from app.services.user_photo import photo_bot, user_photo

PHOTO_ROUTE = "/api/mini/me/photo"
# The browser may keep the photo for an hour; the server's own copy is refreshed daily.
_PHOTO_HEADERS = {"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"}
_NO_PHOTO_HEADERS = {"Cache-Control": "private, max-age=600"}


def register_miniapp_photo(app: FastAPI, *, get_db: Callable) -> None:
    @app.get(PHOTO_ROUTE)
    async def mini_my_photo(request: Request, session: AsyncSession = Depends(get_db)) -> Response:
        user = await load_mini_user(session, request)
        bot = await photo_bot(session, shop_id=mini_scope(request).shop_id)
        bot_user_id, telegram_id = int(user.id), int(user.telegram_id)
        # End the read transaction: a cache miss waits on Telegram.
        await session.rollback()
        data = await user_photo(bot, bot_user_id=bot_user_id, telegram_id=telegram_id) if bot else None
        if not data:
            return Response(status_code=204, headers=_NO_PHOTO_HEADERS)
        return Response(content=data, media_type="image/jpeg", headers=_PHOTO_HEADERS)
