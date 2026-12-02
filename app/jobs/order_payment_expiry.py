"""Scheduler job: close order payments left unfinished past their deadline, across all shops."""

from __future__ import annotations

import logging

from app.db.session import SessionLocal
from app.services.order_payment_expiry import expire_overdue_payments

logger = logging.getLogger(__name__)


async def run_order_payment_expiry() -> None:
    """One bounded sweep; each payment is its own unit, and a failed pass is retried on the next run."""
    try:
        async with SessionLocal() as session:
            closed = await expire_overdue_payments(session)
        if closed:
            logger.info("unfinished order payments expired=%s", closed)
    except Exception:  # noqa: BLE001 - the scheduler must keep running; the next run picks the rows up
        logger.exception("unfinished order payment sweep failed")
