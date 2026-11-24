"""Panel brand: validation, isolation between shops, safe logo handling and who may edit what."""

from __future__ import annotations

import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch


import httpx
from fastapi import Depends, FastAPI, Request
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.panel_brand_pages import MAX_BODY_BYTES, register_panel_brand_pages
from app.api.panel_session import register_panel_session
from app.db import Base
from app.db.models import BotUser, ResellerSetting, Role
from app.services import panel_brand
from app.services.panel_brand import (
    DARK_LOGO_KEY,
    DEFAULT_BRAND,
    LOGO_EDGE,
    LOGO_KEY,
    LOGO_MAX_BYTES,
    NAME_MAX,
    PRESETS,
    BrandError,
    LogoError,
    brand_for_staff,
    clean_brand_name,
    load_brand,
    load_own_values,
    load_scope_logo_urls,
    normalize_color,
    process_logo,
    save_brand,
)
from tests.pgtest import pg_engine

OWNER = {
    "role": "admin",
    "permissions": [],
    "web_owner": True,
}
LEGACY_ADMIN = {"role": "admin", "permissions": []}


def _shop_staff(shop_id: int, permissions: list[str] | None = None) -> dict:
    return {"role": "reseller", "permissions": permissions if permissions is not None else ["shop_settings"], "bot_user_id": shop_id}


def _image_bytes(fmt: str, size: tuple[int, int] = (64, 64), mode: str = "RGBA", color=(200, 30, 30, 255)) -> bytes:
    out = BytesIO()
    Image.new(mode, size, color).save(out, format=fmt)
    return out.getvalue()


def _luminance(hex_color: str) -> float:
    channels = [int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class PresetTests(unittest.TestCase):
    def test_every_preset_text_is_readable_on_its_themes_backgrounds(self) -> None:
        for preset in PRESETS:
            with self.subTest(preset=preset.key):
                for background in ("#09090b", "#0c0c0e"):
                    self.assertGreaterEqual(_contrast(preset.dark_text, background), 4.5)
                    self.assertGreaterEqual(_contrast(preset.dark_brand, background), 3.0)
                for background in ("#ffffff", "#fafafa"):
                    self.assertGreaterEqual(_contrast(preset.light_text, background), 4.5)
                    self.assertGreaterEqual(_contrast(preset.light_brand, background), 3.0)

    def test_keys_are_unique_and_the_default_is_not_a_preset(self) -> None:
        keys = [preset.key for preset in PRESETS]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertNotIn("", keys)

    def test_a_colour_outside_the_presets_is_refused_on_save_and_reads_as_default_after(self) -> None:
        self.assertEqual(normalize_color(" Blue "), "blue")
        self.assertEqual(normalize_color(""), "")
        for raw in ("#ff0000", "red", "blue;}</style>", "expression(1)"):
            with self.subTest(raw=raw), self.assertRaises(BrandError):
                normalize_color(raw)
        self.assertEqual(panel_brand._stored_color("#ff0000"), "")


class NameTests(unittest.TestCase):
    def test_a_name_is_one_clean_line(self) -> None:
        self.assertEqual(clean_brand_name("  فروشگاه \n  من\t"), "فروشگاه من")
        self.assertEqual(clean_brand_name("a​b‮c⁦d"), "abcd")
        self.assertEqual(clean_brand_name(None), "")

    def test_too_long_names_are_refused_with_a_safe_message(self) -> None:
        with self.assertRaisesRegex(BrandError, str(NAME_MAX)):
            clean_brand_name("x" * (NAME_MAX + 1))
        self.assertEqual(len(clean_brand_name("x" * NAME_MAX)), NAME_MAX)


class LogoProcessingTests(unittest.TestCase):
    def test_png_jpeg_and_webp_become_one_128px_png(self) -> None:
        for fmt in ("PNG", "JPEG", "WEBP"):
            with self.subTest(fmt=fmt):
                mode = "RGB" if fmt == "JPEG" else "RGBA"
                out = process_logo(_image_bytes(fmt, (300, 200), mode, (200, 30, 30) if mode == "RGB" else (200, 30, 30, 255)))
                image = Image.open(BytesIO(out))
                self.assertEqual((image.format, image.size, image.mode), ("PNG", (LOGO_EDGE, LOGO_EDGE), "RGBA"))

    def test_a_wide_logo_is_shown_whole_not_cropped(self) -> None:
        image = Image.open(BytesIO(process_logo(_image_bytes("PNG", (400, 100))))).convert("RGBA")
        alpha = image.getchannel("A")
        self.assertEqual(alpha.getbbox(), (0, 48, LOGO_EDGE, 80))  # 128x32 content, centred vertically
        self.assertEqual(alpha.getpixel((0, 0)), 0)

    def test_a_tiny_logo_is_scaled_up_to_the_frame(self) -> None:
        image = Image.open(BytesIO(process_logo(_image_bytes("PNG", (16, 16))))).convert("RGBA")
        self.assertEqual(image.getchannel("A").getbbox(), (0, 0, LOGO_EDGE, LOGO_EDGE))

    def test_vector_text_and_garbage_are_refused(self) -> None:
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><script>alert(1)</script></svg>'
        for label, data in {
            "svg": svg,
            "html": b"<html><script>alert(1)</script></html>",
            "text": b"just text",
            "empty": b"",
            "truncated png": _image_bytes("PNG")[:40],
            "gif": _image_bytes("GIF", mode="P", color=1),
        }.items():
            with self.subTest(label=label), self.assertRaises(LogoError):
                process_logo(data)

    def test_oversized_files_and_huge_pixel_counts_are_refused_before_decoding(self) -> None:
        with self.assertRaisesRegex(LogoError, "۲ مگابایت"):
            process_logo(b"\x89PNG" + b"0" * LOGO_MAX_BYTES)
        huge = _image_bytes("PNG", (6000, 5000), "L", 0)  # compresses to a few KB, 30 million pixels
        self.assertLess(len(huge), LOGO_MAX_BYTES)
        with self.assertRaisesRegex(LogoError, "ابعاد"):
            process_logo(huge)

    def test_metadata_of_the_upload_is_dropped(self) -> None:
        source = Image.new("RGBA", (64, 64), (1, 2, 3, 255))
        exif = Image.Exif()
        exif[0x010E] = "secret description"
        buf = BytesIO()
        source.save(buf, format="PNG", exif=exif.tobytes())
        image = Image.open(BytesIO(process_logo(buf.getvalue())))
        self.assertNotIn("exif", image.info)
        self.assertNotIn(b"secret", process_logo(buf.getvalue()))


class BrandStoreTestCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tmpdir.name)
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        patcher = patch.object(panel_brand, "DATA_DIR", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        panel_brand.invalidate_brand_cache()
        async with self.Session() as session:
            self.shop_a = await self._shop(session, 9001)
            self.shop_b = await self._shop(session, 9002)

    async def asyncTearDown(self) -> None:
        panel_brand.invalidate_brand_cache()
        await self.engine.dispose()
        self._tmpdir.cleanup()

    async def _shop(self, session, telegram_id: int) -> BotUser:
        user = BotUser(
            telegram_id=telegram_id, username=f"s{telegram_id}", full_name=f"shop {telegram_id}",
            role=Role.RESELLER.value, referral_code=f"R{telegram_id}",
        )
        session.add(user)
        await session.commit()
        return user

    def logo_files(self) -> list[str]:
        return sorted(p.name for p in (self.root / "uploads").glob("*")) if (self.root / "uploads").is_dir() else []


class IsolationTests(BrandStoreTestCase):
    async def test_a_shops_brand_never_reaches_another_shop_or_the_platform(self) -> None:
        async with self.Session() as session:
            await save_brand(session, shop_id=self.shop_a.id, name="Shop A", color="blue", logo_bytes=_image_bytes("PNG"))
            a = await load_brand(session, self.shop_a.id)
            b = await load_brand(session, self.shop_b.id)
            platform = await load_brand(session, None)
        self.assertEqual((a.name, a.color, a.has_custom_logo), ("Shop A", "blue", True))
        self.assertTrue(a.logo_url.startswith("/media/uploads/brand_r"))
        self.assertEqual(b, DEFAULT_BRAND)
        self.assertEqual(platform, DEFAULT_BRAND)

    async def test_a_shop_without_its_own_values_shows_the_platforms_field_by_field(self) -> None:
        async with self.Session() as session:
            await save_brand(session, shop_id=None, name="Platform", color="purple", logo_bytes=_image_bytes("PNG"))
            await save_brand(session, shop_id=self.shop_a.id, name="", color="teal")
            a = await load_brand(session, self.shop_a.id)
            b = await load_brand(session, self.shop_b.id)
            platform = await load_brand(session, None)
        self.assertEqual((a.name, a.color), ("Platform", "teal"))
        self.assertEqual(a.logo_url, platform.logo_url)
        self.assertEqual((b.name, b.color, b.logo_url), ("Platform", "purple", platform.logo_url))

    async def test_the_platform_never_sees_a_shops_values(self) -> None:
        async with self.Session() as session:
            await save_brand(session, shop_id=self.shop_a.id, name="Shop A", color="pink", logo_bytes=_image_bytes("PNG"))
            own = await load_own_values(session, None)
        self.assertEqual(own, {"name": "", "logo": "", "logo_dark": "", "color": ""})

    async def test_a_logo_path_that_is_not_the_scopes_own_is_ignored(self) -> None:
        async with self.Session() as session:
            await save_brand(session, shop_id=self.shop_b.id, name="B", color="", logo_bytes=_image_bytes("PNG"))
            b_logo = (await load_own_values(session, self.shop_b.id))["logo"]
            for tampered in (b_logo, "uploads/../bot.db", "/etc/passwd", "uploads/brand_p_aaaaaaaaaaaa.png", "uploads/x/../brand_r1_aaaaaaaaaaaa.png", "http://evil.example/x.png"):
                with self.subTest(tampered=tampered):
                    session.add(ResellerSetting(reseller_user_id=self.shop_a.id, key=LOGO_KEY, value=tampered))
                    await session.commit()
                    panel_brand.invalidate_brand_cache()
                    brand = await load_brand(session, self.shop_a.id)
                    self.assertFalse(brand.has_custom_logo)
                    row = await session.scalar(select(ResellerSetting).where(ResellerSetting.reseller_user_id == self.shop_a.id, ResellerSetting.key == LOGO_KEY))
                    await session.delete(row)
                    await session.commit()

    async def test_saving_again_is_picked_up_at_once_despite_the_cache(self) -> None:
        async with self.Session() as session:
            await save_brand(session, shop_id=self.shop_a.id, name="First", color="")
            self.assertEqual((await load_brand(session, self.shop_a.id)).name, "First")
            await save_brand(session, shop_id=self.shop_a.id, name="Second", color="")
            self.assertEqual((await load_brand(session, self.shop_a.id)).name, "Second")


class DarkLogoTests(BrandStoreTestCase):
    """The second logo, shown in dark mode: stored like the light one, with its own fallback chain."""

    async def _save(self, session, shop_id, *, light=None, dark=None, **kwargs) -> None:
        await save_brand(session, shop_id=shop_id, name="", color="", logo_bytes=light, dark_logo_bytes=dark, **kwargs)

    async def test_the_dark_logo_is_validated_and_re_encoded_like_the_light_one(self) -> None:
        async with self.Session() as session:
            await self._save(session, self.shop_a.id, dark=_image_bytes("JPEG", (300, 200), "RGB", (9, 9, 9)))
            own = await load_own_values(session, self.shop_a.id)
            brand = await load_brand(session, self.shop_a.id)
        self.assertEqual(own["logo"], "")
        self.assertRegex(own["logo_dark"], rf"^uploads/brand_r{self.shop_a.id}_[0-9a-f]{{12}}\.png$")
        stored = Image.open(self.root / own["logo_dark"])
        self.assertEqual((stored.format, stored.size, stored.mode), ("PNG", (LOGO_EDGE, LOGO_EDGE), "RGBA"))
        self.assertEqual(brand.logo_url_dark, f"/media/{own['logo_dark']}")
        self.assertTrue(brand.has_custom_logo_dark)

    async def test_a_refused_dark_logo_changes_nothing_and_leaves_no_file_even_after_a_good_light_one(self) -> None:
        async with self.Session() as session:
            with self.assertRaises(LogoError):
                await self._save(session, self.shop_a.id, light=_image_bytes("PNG"), dark=b"<svg onload=alert(1)>")
            self.assertEqual(await load_brand(session, self.shop_a.id), DEFAULT_BRAND)
        self.assertEqual(self.logo_files(), [])

    async def test_a_failed_settings_write_leaves_neither_new_file(self) -> None:
        async with self.Session() as session:
            with patch.object(panel_brand, "set_settings_bulk", side_effect=RuntimeError("db down")), self.assertRaises(RuntimeError):
                await self._save(session, self.shop_a.id, light=_image_bytes("PNG"), dark=_image_bytes("PNG"))
        self.assertEqual(self.logo_files(), [])

    async def test_the_dark_logo_falls_back_to_the_light_one_and_never_to_nothing(self) -> None:
        async with self.Session() as session:
            await self._save(session, self.shop_a.id, light=_image_bytes("PNG"))
            brand = await load_brand(session, self.shop_a.id)
        self.assertTrue(brand.logo_url.startswith("/media/uploads/brand_r"))
        self.assertEqual(brand.logo_url_dark, brand.logo_url)

    async def test_the_default_brand_uses_the_default_logo_in_both_themes(self) -> None:
        async with self.Session() as session:
            brand = await load_brand(session, self.shop_a.id)
        self.assertEqual((brand.logo_url, brand.logo_url_dark), (panel_brand.DEFAULT_LOGO_URL, panel_brand.DEFAULT_LOGO_URL))

    async def test_a_shop_without_its_own_dark_logo_uses_the_platforms_dark_logo(self) -> None:
        async with self.Session() as session:
            await self._save(session, None, light=_image_bytes("PNG"), dark=_image_bytes("PNG", color=(1, 1, 1, 255)))
            platform = await load_brand(session, None)
            shop = await load_brand(session, self.shop_b.id)
        self.assertNotEqual(platform.logo_url, platform.logo_url_dark)
        self.assertEqual((shop.logo_url, shop.logo_url_dark), (platform.logo_url, platform.logo_url_dark))

    async def test_a_platform_with_only_a_light_logo_shows_it_in_dark_mode_to_every_shop(self) -> None:
        async with self.Session() as session:
            await self._save(session, None, light=_image_bytes("PNG"))
            shop = await load_brand(session, self.shop_a.id)
        self.assertEqual(shop.logo_url_dark, shop.logo_url)
        self.assertTrue(shop.logo_url.startswith("/media/uploads/brand_p_"))

    async def test_a_shops_own_light_logo_beats_the_platforms_dark_logo_in_dark_mode(self) -> None:
        async with self.Session() as session:
            await self._save(session, None, light=_image_bytes("PNG"), dark=_image_bytes("PNG", color=(1, 1, 1, 255)))
            await self._save(session, self.shop_a.id, light=_image_bytes("PNG", color=(5, 5, 5, 255)))
            shop = await load_brand(session, self.shop_a.id)
        self.assertTrue(shop.logo_url.startswith(f"/media/uploads/brand_r{self.shop_a.id}_"))
        self.assertEqual(shop.logo_url_dark, shop.logo_url)

    async def test_a_shops_own_dark_logo_wins_in_dark_mode_only(self) -> None:
        async with self.Session() as session:
            await self._save(session, None, light=_image_bytes("PNG"), dark=_image_bytes("PNG"))
            await self._save(session, self.shop_a.id, light=_image_bytes("PNG"), dark=_image_bytes("PNG"))
            shop = await load_brand(session, self.shop_a.id)
        self.assertRegex(shop.logo_url, rf"^/media/uploads/brand_r{self.shop_a.id}_")
        self.assertRegex(shop.logo_url_dark, rf"^/media/uploads/brand_r{self.shop_a.id}_")
        self.assertNotEqual(shop.logo_url, shop.logo_url_dark)

    async def test_clearing_one_logo_keeps_the_other_and_removes_only_its_file(self) -> None:
        async with self.Session() as session:
            await self._save(session, self.shop_a.id, light=_image_bytes("PNG"), dark=_image_bytes("PNG"))
            before = await load_own_values(session, self.shop_a.id)
            await self._save(session, self.shop_a.id, clear_dark_logo=True)
            after = await load_own_values(session, self.shop_a.id)
            self.assertEqual(self.logo_files(), [Path(before["logo"]).name])
            await self._save(session, self.shop_a.id, clear_logo=True)
            cleared = await load_own_values(session, self.shop_a.id)
        self.assertEqual((after["logo"], after["logo_dark"]), (before["logo"], ""))
        self.assertEqual((cleared["logo"], cleared["logo_dark"]), ("", ""))
        self.assertEqual(self.logo_files(), [])

    async def test_saving_the_name_alone_keeps_both_logos(self) -> None:
        async with self.Session() as session:
            await self._save(session, self.shop_a.id, light=_image_bytes("PNG"), dark=_image_bytes("PNG"))
            before = await load_own_values(session, self.shop_a.id)
            await save_brand(session, shop_id=self.shop_a.id, name="Renamed", color="")
            after = await load_own_values(session, self.shop_a.id)
        self.assertEqual((after["logo"], after["logo_dark"]), (before["logo"], before["logo_dark"]))
        self.assertEqual(len(self.logo_files()), 2)

    async def test_replacing_the_dark_logo_removes_the_old_dark_file_only(self) -> None:
        async with self.Session() as session:
            await self._save(session, self.shop_a.id, light=_image_bytes("PNG"), dark=_image_bytes("PNG"))
            first = await load_own_values(session, self.shop_a.id)
            await self._save(session, self.shop_a.id, dark=_image_bytes("PNG", color=(2, 2, 2, 255)))
            second = await load_own_values(session, self.shop_a.id)
        self.assertEqual(second["logo"], first["logo"])
        self.assertNotEqual(second["logo_dark"], first["logo_dark"])
        self.assertEqual(self.logo_files(), sorted(Path(p).name for p in (first["logo"], second["logo_dark"])))

    async def test_a_shops_dark_logo_never_reaches_another_shop_or_the_platform(self) -> None:
        async with self.Session() as session:
            await self._save(session, self.shop_a.id, dark=_image_bytes("PNG"))
            b = await load_brand(session, self.shop_b.id)
            platform = await load_brand(session, None)
            platform_urls = await load_scope_logo_urls(session, None)
            b_urls = await load_scope_logo_urls(session, self.shop_b.id)
        self.assertEqual((b, platform), (DEFAULT_BRAND, DEFAULT_BRAND))
        self.assertEqual((platform_urls, b_urls), (("", ""), ("", "")))

    async def test_a_dark_path_that_is_not_the_scopes_own_is_ignored(self) -> None:
        async with self.Session() as session:
            await self._save(session, self.shop_b.id, dark=_image_bytes("PNG"))
            b_logo = (await load_own_values(session, self.shop_b.id))["logo_dark"]
            for tampered in (b_logo, "uploads/../bot.db", "/etc/passwd", "uploads/brand_p_aaaaaaaaaaaa.png", "http://evil.example/x.png"):
                with self.subTest(tampered=tampered):
                    session.add(ResellerSetting(reseller_user_id=self.shop_a.id, key=DARK_LOGO_KEY, value=tampered))
                    await session.commit()
                    panel_brand.invalidate_brand_cache()
                    brand = await load_brand(session, self.shop_a.id)
                    self.assertEqual((brand.logo_url_dark, brand.has_custom_logo_dark), (panel_brand.DEFAULT_LOGO_URL, False))
                    self.assertEqual(await load_scope_logo_urls(session, self.shop_a.id), ("", ""))
                    row = await session.scalar(select(ResellerSetting).where(ResellerSetting.reseller_user_id == self.shop_a.id, ResellerSetting.key == DARK_LOGO_KEY))
                    await session.delete(row)
                    await session.commit()

    async def test_the_scope_logo_urls_carry_no_fallback(self) -> None:
        async with self.Session() as session:
            await self._save(session, None, light=_image_bytes("PNG"), dark=_image_bytes("PNG"))
            await self._save(session, self.shop_a.id, light=_image_bytes("PNG"))
            light, dark = await load_scope_logo_urls(session, self.shop_a.id)
            shop_b = await load_scope_logo_urls(session, self.shop_b.id)
        self.assertTrue(light.startswith(f"/media/uploads/brand_r{self.shop_a.id}_"))
        self.assertEqual(dark, "")
        self.assertEqual(shop_b, ("", ""))


class LogoFileTests(BrandStoreTestCase):
    async def test_the_stored_file_is_a_png_with_an_unguessable_name_inside_the_scope_prefix(self) -> None:
        async with self.Session() as session:
            await save_brand(session, shop_id=self.shop_a.id, name="", color="", logo_bytes=_image_bytes("JPEG", mode="RGB", color=(9, 9, 9)))
        (name,) = self.logo_files()
        self.assertRegex(name, rf"^brand_r{self.shop_a.id}_[0-9a-f]{{12}}\.png$")
        self.assertEqual(Image.open(self.root / "uploads" / name).format, "PNG")

    async def test_replacing_or_clearing_removes_only_the_scopes_own_old_file(self) -> None:
        async with self.Session() as session:
            await save_brand(session, shop_id=self.shop_b.id, name="", color="", logo_bytes=_image_bytes("PNG"))
            (b_file,) = self.logo_files()
            await save_brand(session, shop_id=self.shop_a.id, name="", color="", logo_bytes=_image_bytes("PNG"))
            await save_brand(session, shop_id=self.shop_a.id, name="", color="", logo_bytes=_image_bytes("PNG", color=(1, 1, 1, 255)))
            self.assertEqual(len(self.logo_files()), 2)
            self.assertIn(b_file, self.logo_files())
            await save_brand(session, shop_id=self.shop_a.id, name="", color="", clear_logo=True)
            self.assertEqual(self.logo_files(), [b_file])

    async def test_a_refused_upload_changes_nothing_and_leaves_no_file(self) -> None:
        async with self.Session() as session:
            await save_brand(session, shop_id=self.shop_a.id, name="Keep", color="blue")
            with self.assertRaises(LogoError):
                await save_brand(session, shop_id=self.shop_a.id, name="Changed", color="green", logo_bytes=b"<svg onload=alert(1)>")
            brand = await load_brand(session, self.shop_a.id)
        self.assertEqual((brand.name, brand.color), ("Keep", "blue"))
        self.assertEqual(self.logo_files(), [])

    async def test_a_failed_settings_write_does_not_leave_the_new_file_behind(self) -> None:
        async with self.Session() as session:
            with patch.object(panel_brand, "set_settings_bulk", side_effect=RuntimeError("db down")), self.assertRaises(RuntimeError):
                await save_brand(session, shop_id=self.shop_a.id, name="x", color="", logo_bytes=_image_bytes("PNG"))
        self.assertEqual(self.logo_files(), [])

    async def test_a_lookup_failure_shows_the_default_instead_of_breaking_the_page(self) -> None:
        async with self.Session() as session:
            with patch.object(panel_brand, "load_brand", side_effect=RuntimeError("db down")):
                self.assertEqual(await brand_for_staff(session, OWNER), DEFAULT_BRAND)


class BrandRouteTests(BrandStoreTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.staff: dict = {}

        async def get_db():
            async with self.Session() as session:
                yield session

        async def require_staff(request: Request, session=Depends(get_db)) -> dict:
            # As the panel's own dependency does: the brand of the shop this person works for.
            request.state.panel_brand = await brand_for_staff(session, self.staff)
            return self.staff

        app = FastAPI()
        register_panel_brand_pages(app, require_staff=lambda: self.staff, get_db=get_db)
        register_panel_session(app, require_staff=require_staff, cookie_secure=lambda request: False)

        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        await super().asyncTearDown()

    async def _post(self, staff: dict, files=None, **form):
        self.staff.clear()
        self.staff.update(staff)
        return await self.client.post("/panel-brand", data=form, files=files, follow_redirects=False)

    async def _session(self, staff: dict) -> dict:
        """What the React panel reads for its header: ``/api/panel/session``."""
        self.staff.clear()
        self.staff.update(staff)
        panel_brand.invalidate_brand_cache()
        response = await self.client.get("/api/panel/session")
        self.assertEqual(response.status_code, 200)
        return response.json()

    async def test_the_owner_saves_the_platform_brand_and_lands_back_on_the_tab(self) -> None:
        response = await self._post(OWNER, panel_brand_name="Owner Co", panel_brand_color="green")
        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers["location"].startswith("/settings?tab=pwa&saved=1"))
        async with self.Session() as session:
            self.assertEqual((await load_brand(session, None)).name, "Owner Co")

    async def test_a_shop_with_shop_settings_saves_only_its_own_brand_whatever_the_form_says(self) -> None:
        response = await self._post(
            _shop_staff(self.shop_a.id), panel_brand_name="A Co", panel_brand_color="teal",
            shop_id=str(self.shop_b.id), reseller_id=str(self.shop_b.id), scope="platform",
        )
        self.assertTrue(response.headers["location"].startswith("/shop-settings?tab=brand&saved=1"))
        async with self.Session() as session:
            self.assertEqual((await load_brand(session, self.shop_a.id)).name, "A Co")
            self.assertEqual(await load_brand(session, self.shop_b.id), DEFAULT_BRAND)
            self.assertEqual(await load_brand(session, None), DEFAULT_BRAND)

    async def test_everyone_else_is_refused_and_nothing_is_stored(self) -> None:
        for label, staff in {
            "shop staff without shop_settings": _shop_staff(self.shop_a.id, ["orders", "campaigns"]),
            "shop staff with no permissions": _shop_staff(self.shop_a.id, []),
            "reseller without a shop": {"role": "reseller", "permissions": ["shop_settings"], "bot_user_id": None},
            "legacy admin without an owner principal": LEGACY_ADMIN,
            "panel staff": {"role": "pg_staff", "permissions": ["shop_settings"]},
        }.items():
            with self.subTest(label):
                response = await self._post(staff, panel_brand_name="Nope")
                self.assertEqual(response.status_code, 403)
        async with self.Session() as session:
            for scope in (None, self.shop_a.id):
                self.assertEqual(await load_own_values(session, scope), {"name": "", "logo": "", "logo_dark": "", "color": ""})

    async def test_bad_input_is_reported_back_and_stores_nothing(self) -> None:
        svg = ("logo.png", b"<svg onload=alert(1)></svg>", "image/png")
        cases = {
            "colour": {"panel_brand_name": "ok", "panel_brand_color": "#ff0000"},
            "name": {"panel_brand_name": "x" * (NAME_MAX + 1), "panel_brand_color": ""},
        }
        for label, form in cases.items():
            with self.subTest(label):
                response = await self._post(_shop_staff(self.shop_a.id), **form)
                self.assertIn("err=", response.headers["location"])
        response = await self._post(_shop_staff(self.shop_a.id), files={"panel_brand_logo": svg}, panel_brand_name="ok")
        self.assertIn("err=", response.headers["location"])
        async with self.Session() as session:
            self.assertEqual(await load_brand(session, self.shop_a.id), DEFAULT_BRAND)
        self.assertEqual(self.logo_files(), [])

    async def test_an_oversized_body_is_refused_before_it_is_read(self) -> None:
        self.staff.clear()
        self.staff.update(_shop_staff(self.shop_a.id))
        response = await self.client.post(
            "/panel-brand", content=b"x", headers={"content-length": str(MAX_BODY_BYTES + 1), "content-type": "multipart/form-data; boundary=x"},
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 303)
        self.assertIn("err=", response.headers["location"])

    async def test_a_logo_upload_is_stored_and_shown_in_the_header_of_that_shop_only(self) -> None:
        png = ("logo.png", _image_bytes("PNG"), "image/png")
        await self._post(_shop_staff(self.shop_a.id), files={"panel_brand_logo": png}, panel_brand_name="Brand A", panel_brand_color="pink")
        await self._post(_shop_staff(self.shop_b.id), panel_brand_name="Brand B", panel_brand_color="green")
        brand_a = (await self._session(_shop_staff(self.shop_a.id)))["brand"]
        brand_b = (await self._session(_shop_staff(self.shop_b.id)))["brand"]
        self.assertEqual(brand_a["name"], "Brand A")
        self.assertTrue(brand_a["has_custom_logo"])
        self.assertIn("/media/uploads/brand_r", brand_a["logo_url"])
        self.assertEqual(brand_b["name"], "Brand B")
        self.assertFalse(brand_b["has_custom_logo"])
        self.assertNotIn(f"brand_r{self.shop_a.id}_", brand_b["logo_url"])

    async def test_a_hostile_name_reaches_the_header_as_plain_data(self) -> None:
        hostile = '<img src=x onerror="alert(1)">'
        await self._post(OWNER, panel_brand_name=hostile, panel_brand_color="")
        response_name = (await self._session(OWNER))["brand"]["name"]
        # The header is a React component that shows the name as text; the API only ever carries JSON.
        self.assertEqual(response_name, hostile)
        self.assertTrue((await self.client.get("/api/panel/session")).headers["content-type"].startswith("application/json"))

    async def test_the_software_version_is_only_shown_to_the_owner(self) -> None:
        self.assertIsNotNone((await self._session(OWNER))["version"])
        self.assertIsNone((await self._session(_shop_staff(self.shop_a.id)))["version"])

    async def test_without_any_brand_the_header_keeps_the_default(self) -> None:
        brand = (await self._session(_shop_staff(self.shop_a.id)))["brand"]
        self.assertEqual(brand["name"], "ShieldRay")
        self.assertEqual(brand["logo_url"], "/static/logo-64.png")
        self.assertFalse(brand["has_custom_logo"])

    async def test_both_logos_are_uploaded_through_the_form_and_reach_the_session_payload(self) -> None:
        light = ("light.png", _image_bytes("PNG"), "image/png")
        dark = ("dark.png", _image_bytes("PNG", color=(1, 1, 1, 255)), "image/png")
        response = await self._post(
            _shop_staff(self.shop_a.id), files={"panel_brand_logo": light, "panel_brand_logo_dark": dark}, panel_brand_name="Two Logos",
        )
        self.assertIn("saved=1", response.headers["location"])
        brand = (await self._session(_shop_staff(self.shop_a.id)))["brand"]
        self.assertRegex(brand["logo_url"], r"^/media/uploads/brand_r\d+_[0-9a-f]{12}\.png$")
        self.assertRegex(brand["logo_url_dark"], r"^/media/uploads/brand_r\d+_[0-9a-f]{12}\.png$")
        self.assertNotEqual(brand["logo_url"], brand["logo_url_dark"])
        self.assertEqual(len(self.logo_files()), 2)

    async def test_the_dark_logo_has_its_own_clear_checkbox(self) -> None:
        light = ("light.png", _image_bytes("PNG"), "image/png")
        dark = ("dark.png", _image_bytes("PNG"), "image/png")
        await self._post(_shop_staff(self.shop_a.id), files={"panel_brand_logo": light, "panel_brand_logo_dark": dark}, panel_brand_name="x")
        await self._post(_shop_staff(self.shop_a.id), panel_brand_name="x", panel_brand_logo_dark_clear="1")
        async with self.Session() as session:
            own = await load_own_values(session, self.shop_a.id)
        self.assertTrue(own["logo"])
        self.assertEqual(own["logo_dark"], "")
        brand = (await self._session(_shop_staff(self.shop_a.id)))["brand"]
        self.assertEqual(brand["logo_url_dark"], brand["logo_url"])

    async def test_a_bad_dark_logo_is_reported_back_and_stores_neither_logo(self) -> None:
        good = ("light.png", _image_bytes("PNG"), "image/png")
        svg = ("dark.png", b"<svg onload=alert(1)></svg>", "image/png")
        response = await self._post(_shop_staff(self.shop_a.id), files={"panel_brand_logo": good, "panel_brand_logo_dark": svg}, panel_brand_name="x")
        self.assertIn("err=", response.headers["location"])
        async with self.Session() as session:
            self.assertEqual(await load_brand(session, self.shop_a.id), DEFAULT_BRAND)
        self.assertEqual(self.logo_files(), [])

    async def test_a_dark_logo_posted_by_a_shop_lands_in_that_shop_whatever_the_form_says(self) -> None:
        dark = ("dark.png", _image_bytes("PNG"), "image/png")
        await self._post(
            _shop_staff(self.shop_a.id), files={"panel_brand_logo_dark": dark}, panel_brand_name="A",
            shop_id=str(self.shop_b.id), reseller_id=str(self.shop_b.id), scope="platform",
        )
        async with self.Session() as session:
            self.assertTrue((await load_own_values(session, self.shop_a.id))["logo_dark"])
            for other in (self.shop_b.id, None):
                self.assertEqual((await load_own_values(session, other))["logo_dark"], "")

    async def test_staff_who_may_not_edit_cannot_upload_a_dark_logo(self) -> None:
        dark = ("dark.png", _image_bytes("PNG"), "image/png")
        for staff in (_shop_staff(self.shop_a.id, ["orders"]), LEGACY_ADMIN, {"role": "pg_staff", "permissions": ["shop_settings"]}):
            response = await self._post(staff, files={"panel_brand_logo_dark": dark}, panel_brand_name="Nope")
            self.assertEqual(response.status_code, 403)
        self.assertEqual(self.logo_files(), [])

    async def test_a_shop_without_a_dark_logo_sees_the_platforms_in_the_session(self) -> None:
        light = ("light.png", _image_bytes("PNG"), "image/png")
        dark = ("dark.png", _image_bytes("PNG", color=(1, 1, 1, 255)), "image/png")
        await self._post(OWNER, files={"panel_brand_logo": light, "panel_brand_logo_dark": dark}, panel_brand_name="Platform")
        shop = (await self._session(_shop_staff(self.shop_b.id)))["brand"]
        owner = (await self._session(OWNER))["brand"]
        self.assertEqual((shop["logo_url"], shop["logo_url_dark"]), (owner["logo_url"], owner["logo_url_dark"]))
        self.assertIn("brand_p_", shop["logo_url_dark"])

    async def test_without_any_brand_the_session_carries_the_default_dark_logo(self) -> None:
        brand = (await self._session(_shop_staff(self.shop_a.id)))["brand"]
        self.assertEqual(brand["logo_url_dark"], "/static/logo-64.png")


class SettingsTabTests(BrandStoreTestCase):
    """The tab as the settings pages serve it: shop settings (real route) and the Owner's web-app tab."""

    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        from app.api.panel_ops_api import register_panel_ops_api
        from app.api.shop_settings import register_shop_settings

        self.staff = _shop_staff(self.shop_a.id)

        async def get_db():
            async with self.Session() as session:
                yield session

        app = FastAPI()
        register_shop_settings(app, require_staff=lambda: self.staff, get_db=get_db)
        register_panel_ops_api(
            app, require_staff=lambda: self.staff, require_admin=lambda: self.staff,
            require_perm=lambda _perm: (lambda: self.staff), get_db=get_db,
        )
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        await super().asyncTearDown()

    async def test_the_shop_settings_data_serves_the_brand_tab_with_its_saved_values(self) -> None:
        async with self.Session() as session:
            await save_brand(session, shop_id=self.shop_a.id, name="Saved Name", color="purple")
            await save_brand(session, shop_id=self.shop_b.id, name="Other Shop", color="green")
        panel_brand.invalidate_brand_cache()
        response = await self.client.get("/api/panel/shop-settings?tab=brand")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["tab"], "brand")
        self.assertEqual(body["extra"]["name"], "Saved Name")
        # The panel keeps one brand colour: the shop's form neither shows nor sends a colour.
        self.assertNotIn("color", body["extra"])
        self.assertIn("ظاهر و برند", [tab["label"] for group in body["nav"] for tab in group["tabs"]])
        self.assertNotIn("Other Shop", response.text)
        self.assertNotIn("آیکن وب‌اپ", response.text)  # the web-app (PWA) icon belongs to the platform only

    async def test_the_brand_tab_reports_both_logos_and_where_each_comes_from(self) -> None:
        async with self.Session() as session:
            await save_brand(session, shop_id=None, name="", color="", logo_bytes=_image_bytes("PNG"), dark_logo_bytes=_image_bytes("PNG"))
            await save_brand(session, shop_id=self.shop_a.id, name="", color="", dark_logo_bytes=_image_bytes("PNG"))
        panel_brand.invalidate_brand_cache()
        extra = (await self.client.get("/api/panel/shop-settings?tab=brand")).json()["extra"]
        self.assertEqual((extra["has_own_logo"], extra["has_own_logo_dark"]), (False, True))
        self.assertEqual((extra["platform_logo"], extra["platform_logo_dark"]), (True, False))
        self.assertIn("brand_p_", extra["logo_url"])
        self.assertIn(f"brand_r{self.shop_a.id}_", extra["logo_url_dark"])

if __name__ == "__main__":
    unittest.main()
