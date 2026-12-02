"""«سوالات متداول» of the bot settings: the React page, its JSON, and add, edit, order, show or hide, delete, import.

The shop is resolved from the signed-in staff only: the platform owner edits the platform bot's
questions, a shop's staff with ``shop_settings`` edit their own shop's, and anyone else is refused.
No form field names a shop. Rules and validation live in ``app.services.faq``. Ported from upstream
PGClockBot (MIT); upstream renders a page, ShieldRay serves the React page and JSON, and every post
answers with a redirect that ``panel_fetch`` reads as ok/err.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.spa_pages import spa_response
from app.db.models import FaqItem
from app.services.button_styles import STYLE_OPTIONS
from app.services.message_buttons import ButtonInput, buttons_form_context, form_inputs, stored_inputs
from app.services.faq import (
    INHERIT_STYLE,
    MAX_FAQ_ITEMS,
    NOT_FOUND,
    FaqDraft,
    FaqError,
    clean_answer_buttons,
    create_faq_item,
    delete_faq_item,
    draft_of,
    get_faq_item,
    import_legacy_faq,
    list_faq_items,
    move_faq_item,
    update_faq_item,
)
from app.services.rich_text import rich_plain_text
from app.services.settings_tab_groups import FAQ_PAGE
from app.services.shop_scope import is_platform_admin, shop_owner_id
from app.services.users import get_all_settings

logger = logging.getLogger(__name__)

API_PREFIX = "/api/panel"
PERMISSION = "shop_settings"
# Fixed result messages; the address carries only the code, never text to show.
RESULTS = {
    "created": "سوال اضافه شد.",
    "saved": "سوال ذخیره شد.",
    "moved": "ترتیب سوال‌ها عوض شد.",
    "shown": "سوال برای مشتری نمایش داده می‌شود.",
    "hidden": "سوال از دید مشتری پنهان شد.",
    "deleted": "سوال حذف شد.",
    "imported": "متن قبلی به سوال‌ها تبدیل شد.",
}
# The colour choices of a question's button: its own colour, or the «هر سوال متداول» colour of the colours tab.
QUESTION_STYLE_OPTIONS = [(INHERIT_STYLE, "پیش‌فرض سوال‌ها", "default"), *STYLE_OPTIONS]
NO_SHOP = "محدوده فروشگاه مشخص نیست — به این بخش دسترسی ندارید"


@dataclass(frozen=True, slots=True)
class FaqScope:
    """The shop a staff member edits (``None`` = platform) and where its settings live."""

    reseller_id: int | None
    settings_base: str


def faq_scope(staff: dict) -> FaqScope | None:
    """Platform for the owner, the staff's own shop for shop staff, ``None`` for anyone else."""
    if is_platform_admin(staff):
        return FaqScope(None, "/settings")
    shop = shop_owner_id(staff)
    return FaqScope(shop, "/shop-settings") if shop else None


def draft_from_form(form: dict, *, icon: str | None = None) -> FaqDraft:
    """The submitted fields as a draft; ``FaqError`` from the service checks the values.

    The web panel cannot type a premium emoji, so the icon is never read from the form: ``icon`` is the one
    the question already has (set in the bot), kept as it is.
    """
    # "" is the white client default, so only a missing field means «inherit».
    style = str(form.get("button_style", INHERIT_STYLE))
    return FaqDraft(
        question=str(form.get("question") or ""),
        answer=str(form.get("answer") or ""),
        button_style=None if style == INHERIT_STYLE else style,
        icon_custom_emoji_id=icon,
        is_active=str(form.get("is_active") or "") in {"1", "on", "true"},
    )


def button_rows(items: list[ButtonInput]) -> list[dict[str, str]]:
    """Buttons as the web button list fills its rows."""
    return [{"target": i.target, "label": i.label, "url": i.url, "plan": i.plan, "style": i.style} for i in items]


def parse_item_id(raw: object) -> int | None:
    text = str(raw or "")
    return int(text) if text.isdigit() and len(text) <= 10 else None


def _done(code: str) -> RedirectResponse:
    # Only fixed texts of this module go into the address; panel_fetch shows them as the toast.
    return RedirectResponse(f"{FAQ_PAGE}?ok={quote(RESULTS[code])}", status_code=303)


def _failed(reason: str) -> RedirectResponse:
    """A refusal from the FAQ service (its own safe Persian text)."""
    return RedirectResponse(f"{FAQ_PAGE}?err={quote(reason)}", status_code=303)


def _deny() -> RedirectResponse:
    return RedirectResponse("/dashboard?err=" + quote(NO_SHOP), status_code=303)


def faq_payload(items: list[FaqItem], *, legacy: str) -> dict[str, Any]:
    """The page data: every question with its counters, the limit, the colours and whether an import is offered."""
    return {
        "items": [
            {
                "id": int(item.id),
                "question": item.question,
                # Telegram HTML as stored; the React page shows it as text and posts the field back unchanged.
                "answer": item.answer,
                "answer_text": rich_plain_text(item.answer),
                "button_style": item.button_style,
                "icon_custom_emoji_id": item.icon_custom_emoji_id or "",
                "is_active": bool(item.is_active),
                "view_count": int(item.view_count or 0),
                "ticket_count": int(item.ticket_count or 0),
                # The buttons under the answer, in the shared message-button editor's row shape.
                "buttons": button_rows(stored_inputs(item.buttons)),
            }
            for item in items
        ],
        "max_items": MAX_FAQ_ITEMS,
        "can_add": len(items) < MAX_FAQ_ITEMS,
        "has_legacy": bool(legacy.strip()),
        "inherit_style": INHERIT_STYLE,
        "style_options": [{"value": value, "label": label} for value, label in _style_pairs()],
    }


def _style_pairs() -> list[tuple[str, str]]:
    return [(str(option[0]), str(option[1])) for option in QUESTION_STYLE_OPTIONS]


def register_faq_pages(
    app: object,
    *,
    require_perm: Callable[[str], Callable[..., object]],
    get_db: Callable[..., object],
) -> None:
    require_shop = require_perm(PERMISSION)

    @app.get(FAQ_PAGE)
    async def faq_page(staff: dict = Depends(require_shop)) -> Response:
        if faq_scope(staff) is None:
            return _deny()
        return spa_response("faq")

    @app.get(API_PREFIX + FAQ_PAGE)
    async def faq_data(staff: dict = Depends(require_shop), session: AsyncSession = Depends(get_db)) -> JSONResponse:
        scope = faq_scope(staff)
        if scope is None:
            raise HTTPException(403, NO_SHOP)
        items = await list_faq_items(session, reseller_id=scope.reseller_id)
        legacy = ""
        if not items:
            legacy = rich_plain_text((await get_all_settings(session, reseller_id=scope.reseller_id)).get("faq_text"))
        payload = {**faq_payload(items, legacy=legacy), **await buttons_form_context(session, scope.reseller_id)}
        return JSONResponse(payload, headers={"Cache-Control": "no-store"})

    _register_faq_writes(app, require_shop=require_shop, get_db=get_db)


async def _submitted(session: AsyncSession, form: object, scope: FaqScope, *, icon: str | None = None) -> FaqDraft:
    """The form as a draft with its answer buttons checked for this shop; ``FaqError`` with the reason.

    ``icon`` is the premium emoji the question already has (set in the bot); the web never sets one.
    """
    draft = draft_from_form(dict(form), icon=icon)
    draft.buttons = await clean_answer_buttons(session, form_inputs(form), reseller_id=scope.reseller_id)
    return draft


def _register_faq_writes(app: object, *, require_shop: Callable[..., object], get_db: Callable[..., object]) -> None:
    """Add, import, save and the row actions; each answers with a redirect (ok/err)."""

    @app.post(FAQ_PAGE)
    async def faq_create(request: Request, staff: dict = Depends(require_shop), session: AsyncSession = Depends(get_db)):
        scope = faq_scope(staff)
        if scope is None:
            return _deny()
        form = await request.form()
        try:
            await create_faq_item(session, await _submitted(session, form, scope), reseller_id=scope.reseller_id)
        except FaqError as exc:
            return _failed(str(exc))
        return _done("created")

    @app.post(FAQ_PAGE + "/import")
    async def faq_import(staff: dict = Depends(require_shop), session: AsyncSession = Depends(get_db)):
        scope = faq_scope(staff)
        if scope is None:
            return _deny()
        raw = (await get_all_settings(session, reseller_id=scope.reseller_id)).get("faq_text")
        try:
            await import_legacy_faq(session, raw, reseller_id=scope.reseller_id)
        except FaqError as exc:
            return _failed(str(exc))
        return _done("imported")

    @app.post(FAQ_PAGE + "/{item_id}")
    async def faq_update(
        item_id: str, request: Request, staff: dict = Depends(require_shop), session: AsyncSession = Depends(get_db)
    ):
        scope, iid = faq_scope(staff), parse_item_id(item_id)
        if scope is None:
            return _deny()
        form = await request.form()
        try:
            if iid is None:
                raise FaqError(NOT_FOUND)
            stored = await get_faq_item(session, iid, reseller_id=scope.reseller_id)
            draft = await _submitted(session, form, scope, icon=stored.icon_custom_emoji_id)
            await update_faq_item(session, iid, draft, reseller_id=scope.reseller_id)
        except FaqError as exc:
            return _failed(str(exc))
        return _done("saved")

    @app.post(FAQ_PAGE + "/{item_id}/{action}")
    async def faq_action(
        item_id: str, action: str,
        staff: dict = Depends(require_shop), session: AsyncSession = Depends(get_db),
    ):
        scope, iid = faq_scope(staff), parse_item_id(item_id)
        if scope is None:
            return _deny()
        if iid is None or action not in {"up", "down", "show", "hide", "delete"}:
            return _failed("درخواست نامعتبر است.")
        try:
            code = await _apply_action(session, iid, action, scope.reseller_id)
        except FaqError as exc:
            return _failed(str(exc))
        return _done(code)


async def _apply_action(session: AsyncSession, item_id: int, action: str, reseller_id: int | None) -> str:
    """Run one row action; returns its result code."""
    if action == "delete":
        await delete_faq_item(session, item_id, reseller_id=reseller_id)
        return "deleted"
    if action in {"up", "down"}:
        await move_faq_item(session, item_id, step=-1 if action == "up" else 1, reseller_id=reseller_id)
        return "moved"
    item = await get_faq_item(session, item_id, reseller_id=reseller_id)
    draft = draft_of(item)
    draft.is_active = action == "show"
    await update_faq_item(session, item_id, draft, reseller_id=reseller_id)
    return "shown" if draft.is_active else "hidden"
