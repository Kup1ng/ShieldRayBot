"""The pages of the discount model open only for the right staff member.

The exported React pages do not exist in a source checkout, so the response is stubbed to the page
name: what is under test is who may open which route.
"""

from __future__ import annotations

import unittest
from typing import Any
from unittest.mock import patch

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from app.api.reseller_terms_pages import register_reseller_terms_pages

OWNER = {"role": "admin", "web_owner": True, "username": "owner"}


def _shop(*perms: str) -> dict[str, Any]:
    return {"role": "reseller", "bot_user_id": 5, "permissions": list(perms)}


class ResellerTermsPagesTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.staff: dict[str, Any] = OWNER

        def require_admin() -> dict[str, Any]:
            if self.staff is not OWNER:
                raise HTTPException(403, "owner only")
            return self.staff

        def require_perm(key: str):
            def dependency() -> dict[str, Any]:
                # The Owner passes every feature permission, like ``can_shop``.
                if self.staff is not OWNER and key not in self.staff.get("permissions", []):
                    raise HTTPException(403, "denied")
                return self.staff

            return dependency

        app = FastAPI()
        register_reseller_terms_pages(app, require_admin=require_admin, require_perm=require_perm)
        patcher = patch("app.api.reseller_terms_pages.spa_response", lambda page: HTMLResponse(f"page:{page}"))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    async def test_the_owner_opens_the_levels_and_the_charges_to_decide(self) -> None:
        self.assertEqual((await self.client.get("/resellers/levels")).text, "page:resellers/levels")
        self.assertEqual((await self.client.get("/resellers/charges")).text, "page:resellers/charges")

    async def test_a_shop_never_opens_the_owner_pages(self) -> None:
        self.staff = _shop("my_prices", "orders")
        for path in ("/resellers/levels", "/resellers/charges"):
            with self.subTest(path=path):
                self.assertEqual((await self.client.get(path)).status_code, 403)

    async def test_a_shop_with_the_permission_opens_my_prices(self) -> None:
        self.staff = _shop("my_prices")
        self.assertEqual((await self.client.get("/my-prices")).text, "page:my-prices")

    async def test_a_shop_without_the_permission_does_not(self) -> None:
        self.staff = _shop("orders")
        self.assertEqual((await self.client.get("/my-prices")).status_code, 403)

    async def test_the_owner_has_no_shop_and_gets_no_my_prices_page(self) -> None:
        self.staff = OWNER
        self.assertEqual((await self.client.get("/my-prices")).status_code, 403)


if __name__ == "__main__":
    unittest.main()
