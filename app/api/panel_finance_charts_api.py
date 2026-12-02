"""JSON endpoints of the finance charts tab: the filter choices, the customer hint and one chart per call.

Each chart loads on its own, so a failed query blanks only that chart. The shop scope comes from the
session inside the service; the query string only narrows within it.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.finance_analytics import ChartUnavailableError, UnknownChartError, chart_payload
from app.services.finance_analytics_filters import CUSTOMER_TEXT_MAX, ChartQuery
from app.services.finance_analytics_options import charts_overview, customer_lookup
from app.services.finance_panel import FinanceScopeError

NO_STORE = {"Cache-Control": "private, no-store"}
UNKNOWN_CHART = "نمودار پیدا نشد"


async def _answer(load: Awaitable[dict[str, Any]]) -> JSONResponse:
    """The loaded payload, or the service's safe message with the matching status."""
    try:
        return JSONResponse(await load, headers=NO_STORE)
    except (FinanceScopeError, PermissionError) as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except UnknownChartError:
        raise HTTPException(status_code=404, detail=UNKNOWN_CHART) from None
    except ChartUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


def register_panel_finance_charts_api(app: FastAPI, *, require_staff: Callable[..., Any], get_db: Callable[..., Any]) -> None:
    """Register ``/api/panel/finance/charts/...``."""
    router = APIRouter(prefix="/api/panel/finance/charts")

    @router.get("")
    async def finance_charts_overview(staff: dict = Depends(require_staff), session: AsyncSession = Depends(get_db)) -> JSONResponse:
        return await _answer(charts_overview(session, staff))

    @router.get("/customer")
    async def finance_charts_customer(
        customer: Annotated[str, Query(max_length=CUSTOMER_TEXT_MAX)] = "",
        staff: dict = Depends(require_staff),
        session: AsyncSession = Depends(get_db),
    ) -> JSONResponse:
        return await _answer(customer_lookup(session, staff, customer))

    @router.get("/{chart}")
    async def finance_chart(
        chart: str,
        query: Annotated[ChartQuery, Query()],
        staff: dict = Depends(require_staff),
        session: AsyncSession = Depends(get_db),
    ) -> JSONResponse:
        return await _answer(chart_payload(session, staff, chart, query))

    app.include_router(router)
