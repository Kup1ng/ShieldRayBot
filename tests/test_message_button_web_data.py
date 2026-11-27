"""The broadcast pages' data carries the button targets, colours and saved sets a sender may use.

The platform owner may add link buttons; a shop only with the ``broadcast_links`` permission. Saved
button sets belong to one shop (0 = platform), and the page shows only the reader's own.
"""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import MessageButtonPreset, ResellerProfile
from tests.test_update_owner_only import OWNER_SESSION, SHOP_SESSION, RoutesHarness

SHOP_ID = 5
OTHER_SHOP_KEY = 6


def _targets(body: dict) -> list[str]:
    return [target["value"] for group in body["button_target_groups"] for target in group["targets"]]


class ButtonDataCase(RoutesHarness):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        await self.set_shop_permissions("broadcast")
        async with self.sessions() as session:
            session.add_all([
                MessageButtonPreset(shop_key=0, name="پلتفرم", buttons='[{"k":"screen","l":"خرید","t":"shop","s":""}]'),
                MessageButtonPreset(shop_key=SHOP_ID, name="فروشگاه", buttons='[{"k":"screen","l":"کیف","t":"wallet","s":""}]'),
                MessageButtonPreset(shop_key=OTHER_SHOP_KEY, name="دیگری", buttons='[{"k":"screen","l":"x","t":"club","s":""}]'),
            ])
            await session.commit()

    async def set_shop_permissions(self, perms: str) -> None:
        async with self.sessions() as session:
            await session.execute(
                update(ResellerProfile)
                .where(ResellerProfile.user_id == SHOP_ID)
                .values(web_permissions=perms, bot_permissions=perms)
            )
            await session.commit()

    async def data(self, payload: dict, path: str) -> dict:
        response = await self.call(payload, "GET", path)
        self.assertEqual(response.status_code, 200)
        return response.json()


class ButtonDataTests(ButtonDataCase):
    async def test_the_owner_may_add_links_and_sees_only_platform_sets(self) -> None:
        body = await self.data(OWNER_SESSION, "/api/panel/broadcast")
        targets = _targets(body)
        self.assertIn("link", targets)
        self.assertNotIn("renew", targets)
        self.assertEqual([p["name"] for p in body["button_presets"]], ["پلتفرم"])
        self.assertEqual(body["button_max"], 4)

    async def test_a_shop_without_the_links_permission_gets_no_link_target(self) -> None:
        body = await self.data(SHOP_SESSION, "/api/panel/shop-broadcast")
        targets = _targets(body)
        self.assertNotIn("link", targets)
        self.assertIn("shop", targets)
        self.assertEqual([p["name"] for p in body["button_presets"]], ["فروشگاه"])

    async def test_the_links_permission_adds_the_link_target_for_that_shop(self) -> None:
        await self.set_shop_permissions("broadcast,broadcast_links")
        body = await self.data(SHOP_SESSION, "/api/panel/shop-broadcast")
        self.assertIn("link", _targets(body))


class PresetRouteTests(ButtonDataCase):
    async def form(self, payload: dict, path: str, data: dict[str, str]):
        cookie = f"session={self.signer.dumps(payload)}; csrf=token"
        headers = {"cookie": cookie, "x-csrf-token": "token", "origin": "http://panel.test"}
        return await self.client.post(path, headers=headers, data=data)

    async def presets(self) -> list[tuple[int, str]]:
        async with self.sessions() as session:
            rows = await session.execute(select(MessageButtonPreset.shop_key, MessageButtonPreset.name))
            return sorted((int(key), name) for key, name in rows.all())

    async def test_a_shop_saves_a_set_for_its_own_shop_only(self) -> None:
        response = await self.form(
            SHOP_SESSION, "/message-buttons/presets", {"name": "تازه", "btn_target": "services", "btn_label": "سرویس‌ها"}
        )
        self.assertEqual(response.status_code, 303)
        self.assertIn((SHOP_ID, "تازه"), await self.presets())

    async def test_a_shop_cannot_save_a_link_without_the_permission(self) -> None:
        response = await self.form(
            SHOP_SESSION,
            "/message-buttons/presets",
            {"name": "لینک", "btn_target": "link", "btn_label": "سایت", "btn_url": "https://example.com"},
        )
        self.assertIn("err=", response.headers["location"])
        self.assertNotIn((SHOP_ID, "لینک"), await self.presets())

    async def test_a_shop_cannot_delete_another_shops_set(self) -> None:
        async with self.sessions() as session:
            other = await session.scalar(select(MessageButtonPreset.id).where(MessageButtonPreset.shop_key == OTHER_SHOP_KEY))
        response = await self.form(SHOP_SESSION, f"/message-buttons/presets/{other}/delete", {})
        self.assertIn("err=", response.headers["location"])
        self.assertIn((OTHER_SHOP_KEY, "دیگری"), await self.presets())
