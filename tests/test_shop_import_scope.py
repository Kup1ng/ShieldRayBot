"""The shop settings import writes only into the importer's own shop, or the Owner's platform.

``POST /settings/shop-import`` used ``rid = None if is_platform_admin(staff) else shop_owner_id(staff)``.
A non-Owner session that passes the permission check but has no shop id got ``rid=None``, which
``import_shop_bundle`` treats as the platform: it would write the platform settings and, with
``replace_plans``, retire the Owner's plans. Such a session must be refused before anything is read.
"""

from __future__ import annotations

import io
import json
import unittest
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from starlette.datastructures import UploadFile

from app.api.ux20_pages import register_ux20_pages

BUNDLE = json.dumps({"settings": {}, "plans": []}).encode("utf-8")


def _shop_import_endpoint():
    app = FastAPI()
    register_ux20_pages(
        app, render=lambda *a, **k: None, require_staff=lambda: None, require_admin=lambda: None, get_db=lambda: None
    )
    for route in app.routes:
        if getattr(route, "path", None) == "/settings/shop-import" and "POST" in (getattr(route, "methods", None) or set()):
            return route.endpoint
    raise AssertionError("route not found: POST /settings/shop-import")


class ShopImportScopeTests(unittest.IsolatedAsyncioTestCase):
    async def _post(self, staff: dict) -> tuple[object, AsyncMock]:
        endpoint = _shop_import_endpoint()
        importer = AsyncMock(return_value={})
        with patch("app.api.ux20_pages.import_shop_bundle", importer):
            response = await endpoint(
                request=None,
                file=UploadFile(io.BytesIO(BUNDLE), filename="bundle.json"),
                replace_plans="1",
                staff=staff,
                session=AsyncMock(),
            )
        return response, importer

    async def test_a_shop_session_without_a_shop_id_is_refused_before_any_import(self) -> None:
        response, importer = await self._post({"role": "reseller", "permissions": ["shop_settings"]})
        importer.assert_not_awaited()
        self.assertEqual(response.headers["location"], "/home")

    async def test_a_bare_admin_without_the_owner_marker_is_refused(self) -> None:
        response, importer = await self._post({"role": "admin", "permissions": ["shop_settings"]})
        importer.assert_not_awaited()
        self.assertEqual(response.headers["location"], "/home")

    async def test_a_shop_imports_into_its_own_shop_only(self) -> None:
        _response, importer = await self._post({"role": "reseller", "bot_user_id": 7, "permissions": ["shop_settings"]})
        importer.assert_awaited_once()
        self.assertEqual(importer.await_args.kwargs["reseller_id"], 7)

    async def test_a_shop_without_the_permission_is_refused(self) -> None:
        response, importer = await self._post({"role": "reseller", "bot_user_id": 7, "permissions": []})
        importer.assert_not_awaited()
        self.assertEqual(response.headers["location"], "/home")

    async def test_the_owner_imports_into_the_platform(self) -> None:
        _response, importer = await self._post({"role": "admin", "web_owner": True})
        importer.assert_awaited_once()
        self.assertIsNone(importer.await_args.kwargs["reseller_id"])


if __name__ == "__main__":
    unittest.main()
