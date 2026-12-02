"""Signed links to the photos and videos of connection guides, for the Mini App.

An ``<img>`` or ``<video>`` tag cannot send the Telegram sign-in header, so the media route
cannot verify the person itself. ``/api/mini/guides`` has verified the person and the Mini App's
shop; it hands out links whose token carries that shop, the media id and an expiry under an
HMAC keyed from ``WEB_SECRET``. The media route trusts only what the signature covers, so the
shop is never taken from anything the browser can choose.

Expiries are rounded up to the hour, so one media item keeps the same link for an hour and the
browser cache can reuse what it already downloaded.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from dataclasses import dataclass

from app.config import get_settings
from app.services.guide_media import is_media_id
from app.services.security_policy import is_placeholder_secret
from app.services.setup_wizard import ensure_web_secret

LINK_TTL_SEC = 24 * 3600  # as long as the Mini App's own Telegram sign-in stays valid
LINK_BUCKET_SEC = 3600
_KEY_LABEL = b"shieldray:guide-media-link:v1"
_PLATFORM_TAG = "p"
_TOKEN = re.compile(r"^(p|[1-9][0-9]{0,18})\.([0-9]{10})\.([0-9a-f]{32})$")


@dataclass(frozen=True, slots=True)
class LinkScope:
    """The shop a link was signed for; ``shop_id`` None is the platform."""

    shop_id: int | None


def _signing_key() -> bytes:
    secret = (get_settings().web_secret or "").strip()
    if is_placeholder_secret(secret):
        secret = ensure_web_secret()
    # A key of its own, so a link signature can never stand in for a session cookie's.
    return hmac.new(secret.encode("utf-8"), _KEY_LABEL, hashlib.sha256).digest()


def _signature(tag: str, media_id: str, expires: int) -> str:
    message = f"{tag}|{media_id}|{expires}".encode()
    return hmac.new(_signing_key(), message, hashlib.sha256).hexdigest()[:32]


def sign_media_link(shop_id: int | None, media_id: str, *, now: float | None = None) -> str:
    """The token for one media item of ``shop_id``'s guides (None = platform)."""
    moment = int(time.time() if now is None else now)
    expires = (moment // LINK_BUCKET_SEC + 1) * LINK_BUCKET_SEC + LINK_TTL_SEC
    tag = _PLATFORM_TAG if shop_id is None else str(int(shop_id))
    return f"{tag}.{expires}.{_signature(tag, media_id, expires)}"


def read_media_link(media_id: str, token: str, *, now: float | None = None) -> LinkScope | None:
    """The scope a valid, unexpired token was signed for; ``None`` for anything else."""
    if not is_media_id(media_id):
        return None
    match = _TOKEN.match(token or "")
    if match is None:
        return None
    tag, raw_expires, signature = match.groups()
    expires = int(raw_expires)
    moment = time.time() if now is None else now
    if not moment <= expires <= moment + LINK_TTL_SEC + LINK_BUCKET_SEC:
        return None
    if not secrets.compare_digest(signature, _signature(tag, media_id, expires)):
        return None
    return LinkScope(shop_id=None if tag == _PLATFORM_TAG else int(tag))
