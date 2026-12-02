import unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock, patch

from aiogram.types import MessageEntity

from app.bot.handlers import plan_catalog_manage as pcm
from app.services.catalog_descriptions import description_html

PREMIUM = MessageEntity(type="custom_emoji", offset=0, length=1, custom_emoji_id="77")
PREMIUM_HTML = '<tg-emoji emoji-id="77">⭐</tg-emoji>'


def _state(data: dict) -> MagicMock:
    state = MagicMock()
    state.get_data = AsyncMock(return_value=data)
    state.set_state = AsyncMock()
    state.clear = AsyncMock()
    return state


def _message(text: str, entities: list | None = None) -> MagicMock:
    message = MagicMock()
    message.text = text
    message.entities = entities or []
    message.answer = AsyncMock()
    return message


class CategoryDescriptionBotTests(unittest.IsolatedAsyncioTestCase):
    async def _save(self, text: str, entities: list | None = None) -> AsyncMock:
        update = AsyncMock()
        with patch.object(pcm, "resolve_catalog_staff", AsyncMock(return_value={"role": "admin"})), \
             patch.object(pcm, "_pcm_ui", AsyncMock(return_value={})), \
             patch.object(pcm, "finish_text_step", AsyncMock()), \
             patch("app.services.plan_categories.update_category", update), \
             patch("app.services.plan_categories.list_categories", AsyncMock(return_value=[])):
            await pcm.pcm_cat_desc_save(
                _message(text, entities), _state({"_pcm_edit_cat_id": 7}), MagicMock(), MagicMock()
            )
        return update

    async def test_text_is_saved_as_category_description(self) -> None:
        update = await self._save("پلن‌های ماهانه")
        self.assertEqual(update.await_args.kwargs["description"], "پلن‌های ماهانه")

    async def test_dash_clears_category_description(self) -> None:
        update = await self._save("-")
        self.assertEqual(update.await_args.kwargs["description"], "")
        self.assertIsNone(update.await_args.kwargs["description_rich"])

    async def test_premium_emoji_of_the_description_are_kept(self) -> None:
        update = await self._save("⭐ پرسرعت", [PREMIUM])
        saved = NS(**{k: update.await_args.kwargs[k] for k in ("description", "description_rich")})
        self.assertEqual(description_html(saved), f"{PREMIUM_HTML} پرسرعت")


if __name__ == "__main__":
    unittest.main()
