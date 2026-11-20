"""JSON endpoints of the reseller discount model: the Owner's terms and levels, a shop's own prices.

Owner endpoints need the Owner (``require_admin``). Shop endpoints need the ``my_prices``
feature permission and always act on the signed-in shop, never on an id from the request.
Unsafe methods go through the panel's CSRF middleware like every other panel mutation.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import Body, Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.id_params import DbId
from app.db.models import ResellerOrderCharge
from app.services.reseller_charges import list_review_charges, resolve_review_charge
from app.services.reseller_terms import (
    create_level,
    delete_level,
    get_level,
    level_payload,
    levels_view,
    my_prices_view,
    owner_terms_view,
    parse_level,
    parse_terms,
    set_my_sale_price,
    update_level,
    update_owner_terms,
)
from app.services.shop_scope import shop_owner_id

MY_PRICES_PERMISSION = "my_prices"
NO_STORE = {"Cache-Control": "private, no-store"}
NOT_A_SHOP = "این بخش فقط برای فروشگاه‌هاست"
BAD_BODY = "درخواست نامعتبر است"
CHARGE_NOT_OPEN = "این هزینه منتظر تصمیم نیست"


def _json(payload: dict[str, Any], status_code: int = 200) -> JSONResponse:
    return JSONResponse(payload, status_code=status_code, headers=NO_STORE)


def _object(body: object) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise HTTPException(400, BAD_BODY)
    return body


def _shop_of(staff: dict) -> int:
    shop_id = shop_owner_id(staff)
    if shop_id is None:
        raise HTTPException(403, NOT_A_SHOP)
    return shop_id


def _charge_payload(charge: ResellerOrderCharge) -> dict[str, Any]:
    return {
        "id": int(charge.id),
        "order_id": charge.order_id,
        "reseller_id": int(charge.reseller_id),
        "kind": charge.kind,
        "status": charge.status,
        "list_amount": int(charge.list_amount),
        "percent": int(charge.percent),
        "charged_amount": int(charge.charged_amount),
        "created_at": charge.created_at.isoformat() if charge.created_at else None,
    }


def _parsed(parser: Callable[[dict[str, Any]], Any], body: object) -> Any:
    try:
        return parser(_object(body))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None


async def _run(action: Any) -> Any:
    """Await a service call; expected refusals become safe HTTP answers."""
    try:
        return await action
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None


def _register_owner_terms(app: FastAPI, *, require_admin: Callable[..., Any], get_db: Callable[..., Any]) -> None:
    @app.get("/api/panel/resellers/{reseller_id}/terms")
    async def reseller_terms(
        reseller_id: DbId, staff: dict = Depends(require_admin), session: AsyncSession = Depends(get_db)
    ) -> JSONResponse:
        return _json(await _run(owner_terms_view(session, reseller_id)))

    @app.put("/api/panel/resellers/{reseller_id}/terms")
    async def save_reseller_terms(
        reseller_id: DbId,
        body: Any = Body(...),
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ) -> JSONResponse:
        data = _parsed(parse_terms, body)
        await _run(update_owner_terms(session, reseller_id, data))
        return _json(await _run(owner_terms_view(session, reseller_id)))


def _register_levels(app: FastAPI, *, require_admin: Callable[..., Any], get_db: Callable[..., Any]) -> None:
    @app.get("/api/panel/reseller-levels")
    async def reseller_levels(staff: dict = Depends(require_admin), session: AsyncSession = Depends(get_db)) -> JSONResponse:
        return _json({"levels": await levels_view(session)})

    @app.post("/api/panel/reseller-levels")
    async def add_reseller_level(
        body: Any = Body(...), staff: dict = Depends(require_admin), session: AsyncSession = Depends(get_db)
    ) -> JSONResponse:
        data = _parsed(parse_level, body)
        level = await _run(create_level(session, data))
        return _json({"level": level_payload(level)}, status_code=201)

    @app.get("/api/panel/reseller-levels/{level_id}")
    async def reseller_level(
        level_id: DbId, staff: dict = Depends(require_admin), session: AsyncSession = Depends(get_db)
    ) -> JSONResponse:
        return _json({"level": level_payload(await _run(get_level(session, level_id)))})

    @app.put("/api/panel/reseller-levels/{level_id}")
    async def edit_reseller_level(
        level_id: DbId,
        body: Any = Body(...),
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ) -> JSONResponse:
        data = _parsed(parse_level, body)
        return _json({"level": level_payload(await _run(update_level(session, level_id, data)))})

    @app.delete("/api/panel/reseller-levels/{level_id}")
    async def remove_reseller_level(
        level_id: DbId, staff: dict = Depends(require_admin), session: AsyncSession = Depends(get_db)
    ) -> JSONResponse:
        await _run(delete_level(session, level_id))
        return _json({"ok": True})


def _register_charge_review(app: FastAPI, *, require_admin: Callable[..., Any], get_db: Callable[..., Any]) -> None:
    @app.get("/api/panel/reseller-charges/review")
    async def reseller_charges_review(
        staff: dict = Depends(require_admin), session: AsyncSession = Depends(get_db)
    ) -> JSONResponse:
        return _json({"charges": [_charge_payload(charge) for charge in await list_review_charges(session)]})

    @app.post("/api/panel/reseller-charges/{charge_id}/resolve")
    async def resolve_reseller_charge(
        charge_id: DbId,
        body: Any = Body(...),
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ) -> JSONResponse:
        applied = _object(body).get("applied")
        if not isinstance(applied, bool):
            raise HTTPException(400, BAD_BODY)
        if not await resolve_review_charge(session, charge_id, applied=applied):
            raise HTTPException(409, CHARGE_NOT_OPEN)
        return _json({"ok": True})


def _register_my_prices(app: FastAPI, *, require_my_prices: Callable[..., Any], get_db: Callable[..., Any]) -> None:
    @app.get("/api/panel/my-prices")
    async def my_prices(staff: dict = Depends(require_my_prices), session: AsyncSession = Depends(get_db)) -> JSONResponse:
        return _json(await _run(my_prices_view(session, _shop_of(staff))))

    @app.put("/api/panel/my-prices/{plan_id}")
    async def set_my_price(
        plan_id: DbId,
        body: Any = Body(...),
        staff: dict = Depends(require_my_prices),
        session: AsyncSession = Depends(get_db),
    ) -> JSONResponse:
        shop_id = _shop_of(staff)
        payload = _object(body)
        if "sale_price" not in payload:
            raise HTTPException(400, BAD_BODY)
        price = await _run(set_my_sale_price(session, reseller_id=shop_id, plan_id=plan_id, sale_price=payload["sale_price"]))
        return _json({"plan_id": int(plan_id), "sale_price": price})


def register_reseller_terms_api(
    app: FastAPI,
    *,
    require_admin: Callable[..., Any],
    require_perm: Callable[[str], Callable[..., Any]],
    get_db: Callable[..., Any],
) -> None:
    """Register the Owner's terms, levels and charge review, and a shop's own prices."""
    _register_owner_terms(app, require_admin=require_admin, get_db=get_db)
    _register_levels(app, require_admin=require_admin, get_db=get_db)
    _register_charge_review(app, require_admin=require_admin, get_db=get_db)
    _register_my_prices(app, require_my_prices=require_perm(MY_PRICES_PERMISSION), get_db=get_db)
