"""Mini App guide media: signed links, shop isolation, Range requests, and what the guide list carries."""

from __future__ import annotations

import json
import re
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.api.miniapp_guide_media import MEDIA_ROUTE, guide_media_url
from app.services import guide_media
from app.services.connection_guides import SETTING_KEY as GUIDES_KEY
from app.services.guide_media_links import LINK_BUCKET_SEC, LINK_TTL_SEC, read_media_link, sign_media_link
from app.services.users import clear_settings_cache, set_setting
from tests.test_miniapp_shop_readonly import OTHER_SHOP, SHOP, ShopFixture

JPEG = b"\xff\xd8\xff\xe0" + bytes(range(64))
MP4 = b"\x00\x00\x00\x18ftypmp42" + bytes(range(200))
OTHER_JPEG = b"\xff\xd8\xff\xe1" + b"other-shop" * 8
PLATFORM_JPEG = b"\xff\xd8\xff\xe2" + b"platform" * 8
HOSTILE = "<b>مرحله</b> <script>alert(1)</script>"
STEP, VIDEO, BOT_ONLY, HIDDEN, RESELLER_ONLY = "a1a1a1a1a1a1", "b2b2b2b2b2b2", "c3c3c3c3c3c3", "d4d4d4d4d4d4", "e5e5e5e5e5e5"
OTHER_STEP, PLATFORM_STEP, BORROWED = "f6f6f6f6f6f6", "0a0a0a0a0a0a", "1b1b1b1b1b1b"
URL = re.compile(r"^/api/mini/guide-media/([0-9a-f]{12})/((?:p|[1-9][0-9]*)\.[0-9]{10}\.[0-9a-f]{32})$")


class MediaLinkTests(unittest.TestCase):
    def test_a_link_opens_only_its_own_media_in_its_own_scope_until_it_expires(self) -> None:
        now = 1_790_000_000.0
        token = sign_media_link(SHOP, STEP, now=now)
        self.assertEqual(read_media_link(STEP, token, now=now).shop_id, SHOP)
        self.assertEqual(read_media_link(STEP, sign_media_link(None, STEP, now=now), now=now).shop_id, None)
        tag, expires, signature = token.split(".")
        forged = {
            "another media id": (OTHER_STEP, token),
            "another shop": (STEP, f"{OTHER_SHOP}.{expires}.{signature}"),
            "the platform": (STEP, f"p.{expires}.{signature}"),
            "an earlier expiry": (STEP, f"{tag}.{int(expires) - LINK_BUCKET_SEC}.{signature}"),
            "a flipped signature": (STEP, f"{tag}.{expires}.{signature[:-1]}{'0' if signature[-1] != '0' else '1'}"),
            "a malformed media id": ("../../etc", token),
            "an upper-case media id": (STEP.upper(), token),
            "no token": (STEP, ""),
            "a shop id of zero": (STEP, f"0.{expires}.{signature}"),
        }
        for label, (media_id, candidate) in forged.items():
            with self.subTest(label):
                self.assertIsNone(read_media_link(media_id, candidate, now=now))
        self.assertIsNone(read_media_link(STEP, token, now=int(expires) + 1), "expired")
        self.assertIsNone(read_media_link(STEP, token, now=now - LINK_TTL_SEC), "dated too far ahead")

    def test_a_link_stays_the_same_within_the_hour(self) -> None:
        hour = 1_790_000_000 // LINK_BUCKET_SEC * LINK_BUCKET_SEC
        self.assertEqual(sign_media_link(SHOP, STEP, now=hour + 1), sign_media_link(SHOP, STEP, now=hour + LINK_BUCKET_SEC - 1))
        self.assertNotEqual(sign_media_link(SHOP, STEP, now=hour + 1), sign_media_link(SHOP, STEP, now=hour + LINK_BUCKET_SEC))


class MiniAppGuideMediaTests(ShopFixture):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = patch.object(guide_media, "GUIDE_MEDIA_DIR", Path(folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        shop_photo = guide_media.write_media_file(JPEG, "jpg", reseller_id=SHOP)
        shop_video = guide_media.write_media_file(MP4, "mp4", reseller_id=SHOP)
        other_photo = guide_media.write_media_file(OTHER_JPEG, "jpg", reseller_id=OTHER_SHOP)
        platform_photo = guide_media.write_media_file(PLATFORM_JPEG, "jpg", reseller_id=None)
        shop_guides = [
            {"id": "shopguide", "title": "راهنمای فروشگاه", "body": "متن", "audience": "user", "media": [
                {"id": VIDEO, "kind": "video", "file": shop_video, "caption": "ویدیوی اتصال"},
                {"id": STEP, "kind": "photo", "file": shop_photo, "caption": HOSTILE},
                {"id": BOT_ONLY, "kind": "photo", "tg": {"222222": "TG_FILE_ID_SECRET"}},
            ]},
            {"id": "off", "title": "خاموش", "body": "x", "audience": "user", "enabled": False,
             "media": [{"id": HIDDEN, "kind": "photo", "file": shop_photo}]},
            {"id": "panel", "title": "پنل نماینده", "body": "x", "audience": "reseller",
             "media": [{"id": RESELLER_ONLY, "kind": "photo", "file": shop_photo}]},
        ]
        # The other shop's guides name this shop's file under a media id of their own.
        other_guides = [{"id": "g", "title": "راهنما", "body": "x", "audience": "user", "media": [
            {"id": OTHER_STEP, "kind": "photo", "file": other_photo},
            {"id": BORROWED, "kind": "photo", "file": shop_photo},
        ]}]
        platform_guides = [{"id": "g", "title": "راهنما", "body": "x", "audience": "user",
                            "media": [{"id": PLATFORM_STEP, "kind": "photo", "file": platform_photo}]}]
        async with self.Session() as session:
            await set_setting(session, GUIDES_KEY, json.dumps(shop_guides), reseller_id=SHOP)
            await set_setting(session, GUIDES_KEY, json.dumps(other_guides), reseller_id=OTHER_SHOP)
            await set_setting(session, GUIDES_KEY, json.dumps(platform_guides))
        clear_settings_cache()

    async def shop_media(self) -> dict[str, str]:
        response = await self.shop_get("/api/mini/guides")
        self.assertEqual(response.status_code, 200, response.text)
        guide = next(g for g in response.json()["guides"] if g["id"] == "shopguide")
        return {item["id"]: item["url"] for item in guide["media"]}

    async def test_the_guide_list_carries_only_what_the_slideshow_needs(self) -> None:
        response = await self.shop_get("/api/mini/guides")
        guides = response.json()["guides"]
        self.assertEqual([g["id"] for g in guides], ["shopguide"])
        guide = guides[0]
        self.assertEqual([(m["id"], m["kind"], m["caption"]) for m in guide["media"]], [
            (STEP, "photo", HOSTILE), (VIDEO, "video", "ویدیوی اتصال"),
        ], "steps first, then videos; the text is left for the page to escape")
        self.assertEqual({key for m in guide["media"] for key in m}, {"id", "kind", "url", "caption"})
        self.assertEqual((guide["media_count"], guide["bot_only_count"]), (3, 1))
        for item in guide["media"]:
            match = URL.match(item["url"])
            self.assertIsNotNone(match, item["url"])
            self.assertEqual(match.group(1), item["id"])
            self.assertTrue(match.group(2).startswith(f"{SHOP}."), "signed for the Mini App's own shop")
        for leak in ("TG_FILE_ID_SECRET", ".jpg", ".mp4", "guide_media"):
            self.assertNotIn(leak, response.text)

    async def test_the_shops_customer_gets_the_file_with_safe_headers(self) -> None:
        response = await self.client.get((await self.shop_media())[STEP])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, JPEG)
        self.assertEqual(response.headers["content-type"], "image/jpeg")
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")
        self.assertEqual(response.headers["cache-control"], "private, max-age=3600")
        self.assertEqual(response.headers["accept-ranges"], "bytes")

    async def test_a_video_answers_range_requests_so_it_can_seek(self) -> None:
        url = (await self.shop_media())[VIDEO]
        response = await self.client.get(url, headers={"Range": "bytes=2-9"})
        self.assertEqual(response.status_code, 206)
        self.assertEqual(response.content, MP4[2:10])
        self.assertEqual(response.headers["content-range"], f"bytes 2-9/{len(MP4)}")
        self.assertEqual(response.headers["content-type"], "video/mp4")
        tail = await self.client.get(url, headers={"Range": f"bytes={len(MP4) - 4}-"})
        self.assertEqual((tail.status_code, tail.content), (206, MP4[-4:]))
        beyond = await self.client.get(url, headers={"Range": f"bytes={len(MP4) + 10}-"})
        self.assertEqual(beyond.status_code, 416)

    async def test_a_shop_never_gets_another_scopes_media(self) -> None:
        await self.shop_media()
        refused = {
            "the other shop's media on this shop's link": guide_media_url(SHOP, OTHER_STEP),
            "the platform's media on this shop's link": guide_media_url(SHOP, PLATFORM_STEP),
            "this shop's media on the other shop's link": guide_media_url(OTHER_SHOP, STEP),
            "this shop's media on the platform's link": guide_media_url(None, STEP),
            "this shop's file named in the other shop's guide": guide_media_url(OTHER_SHOP, BORROWED),
            "a disabled guide": guide_media_url(SHOP, HIDDEN),
            "a guide for resellers": guide_media_url(SHOP, RESELLER_ONLY),
            "a photo only a bot holds": guide_media_url(SHOP, BOT_ONLY),
        }
        for label, url in refused.items():
            with self.subTest(label):
                self.assertEqual((await self.client.get(url)).status_code, 404)
        own = {OTHER_SHOP: (OTHER_STEP, OTHER_JPEG), None: (PLATFORM_STEP, PLATFORM_JPEG)}
        for shop, (media_id, data) in own.items():
            with self.subTest(owner=shop):
                response = await self.client.get(guide_media_url(shop, media_id))
                self.assertEqual((response.status_code, response.content), (200, data))

    async def test_a_tampered_unknown_malformed_or_expired_link_is_not_found(self) -> None:
        url = (await self.shop_media())[STEP]
        media_id, token = URL.match(url).groups()
        _tag, expires, signature = token.split(".")
        stale = sign_media_link(SHOP, STEP, now=time.time() - LINK_TTL_SEC - 2 * LINK_BUCKET_SEC)
        for path in (
            f"{MEDIA_ROUTE}/{media_id}/{OTHER_SHOP}.{expires}.{signature}",
            f"{MEDIA_ROUTE}/ffffffffffff/{sign_media_link(SHOP, 'ffffffffffff')}",
            f"{MEDIA_ROUTE}/ZZZZ/{token}",
            f"{MEDIA_ROUTE}/%2e%2e%2f%2e%2e/{token}",
            f"{MEDIA_ROUTE}/{media_id}/not-a-token",
            f"{MEDIA_ROUTE}/{media_id}/{stale}",
            f"{MEDIA_ROUTE}/{media_id}",
        ):
            with self.subTest(path=path):
                self.assertEqual((await self.client.get(path)).status_code, 404)

    async def test_nothing_is_served_while_the_mini_app_is_off(self) -> None:
        url = (await self.shop_media())[STEP]
        off = SimpleNamespace(miniapp_enabled=False)
        with patch("app.services.miniapp_auth.get_settings", return_value=off):
            self.assertEqual((await self.client.get(url)).status_code, 404)


if __name__ == "__main__":
    unittest.main()
