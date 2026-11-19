"""Additional bulk table ops — plans, resellers, PG, broadcast, panel tickets."""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import BotUser, ChargeCode, ResellerPlan
from app.services.gift_codes import gift_code_scope
from app.services.staff_audit import actor_from_staff, add_staff_action
from app.services.table_bulk import parse_bulk_ids

logger = logging.getLogger(__name__)


async def bulk_reseller_app_action(
    session: AsyncSession,
    staff: dict,
    app_ids: list[int],
    action: str,
) -> tuple[int, int]:
    from app.services.resellers import (
        approve_application,
        get_application,
        get_reseller_panel_base_url,
        reject_application,
    )

    ids = parse_bulk_ids(app_ids)
    ok = fail = 0
    for aid in ids:
        app = await get_application(session, aid)
        if not app:
            fail += 1
            continue
        try:
            if action == "approve":
                if app.status != "awaiting_approval":
                    fail += 1
                    continue
                await approve_application(
                    session,
                    app,
                    reviewer_tg=0,
                    panel_base_url=await get_reseller_panel_base_url(session),
                )
            elif action == "reject":
                if app.status not in {"awaiting_approval", "pending_payment"}:
                    fail += 1
                    continue
                await reject_application(session, app, reviewer_tg=0)
            else:
                fail += 1
                continue
            ok += 1
        except Exception:
            logger.debug("bulk reseller app %s failed id=%s", action, aid, exc_info=True)
            fail += 1
    return ok, fail


async def bulk_revoke_resellers(
    session: AsyncSession,
    staff: dict,
    user_ids: list[int],
    *,
    reason: str,
) -> tuple[int, int]:
    from app.services.notifications import actor_label_from_staff, notify_reseller_revoked
    from app.services.resellers import revoke_reseller

    reason = (reason or "").strip()
    if len(reason) < 3:
        return 0, len(parse_bulk_ids(user_ids))

    ids = parse_bulk_ids(user_ids)
    ok = fail = 0
    actor = actor_label_from_staff(staff)
    for uid in ids:
        try:
            info = await revoke_reseller(
                session, uid, delete_pg_admin=True, reason=reason
            )
            user = await session.get(BotUser, uid)
            try:
                if user:
                    await notify_reseller_revoked(
                        int(info["telegram_id"]),
                        reason,
                        session=session,
                        user=user,
                        actor=actor,
                    )
                else:
                    await notify_reseller_revoked(int(info["telegram_id"]), reason)
            except Exception:
                logger.debug("bulk revoke notify failed uid=%s", uid, exc_info=True)
            ok += 1
        except Exception:
            logger.debug("bulk revoke reseller failed uid=%s", uid, exc_info=True)
            fail += 1
    return ok, fail


async def bulk_delete_reseller_users(
    session: AsyncSession,
    staff: dict,
    user_ids: list[int],
    *,
    reason: str,
) -> tuple[int, int]:
    from app.services.notifications import actor_label_from_staff, notify_account_edit
    from app.services.shop_scope import ShopScopeError, assert_bot_user_in_scope
    from app.services.users import delete_bot_user

    reason = (reason or "").strip()
    if len(reason) < 3:
        return 0, len(parse_bulk_ids(user_ids))

    ids = parse_bulk_ids(user_ids)
    ok = fail = 0
    actor = actor_label_from_staff(staff)
    actor_id = staff.get("bot_user_id")
    for uid in ids:
        user = await session.get(BotUser, uid)
        if not user:
            fail += 1
            continue
        try:
            assert_bot_user_in_scope(staff, user)
        except ShopScopeError:
            fail += 1
            continue
        try:
            await notify_account_edit(
                session,
                user=user,
                event="user_delete",
                reason=reason,
                actor=actor,
            )
            await delete_bot_user(session, uid, actor_user_id=actor_id)
            ok += 1
        except Exception:
            logger.debug("bulk delete reseller user failed uid=%s", uid, exc_info=True)
            fail += 1
            try:
                await session.rollback()
            except Exception:
                logger.debug("bulk_delete_reseller_users: ignored failure", exc_info=True)
    return ok, fail


async def bulk_shop_plan_action(
    session: AsyncSession,
    staff: dict,
    plan_ids: list[int],
    action: str,
) -> tuple[int, int, str | None]:
    from app.services.plans_catalog import (
        PlanDeleteBlocked,
        delete_shop_plan,
        get_owned_plan,
    )

    ids = parse_bulk_ids(plan_ids)
    ok = fail = 0
    first_err: str | None = None
    for pid in ids:
        plan = await get_owned_plan(session, pid, staff)
        if not plan or getattr(plan, "is_trial", False):
            fail += 1
            continue
        try:
            async with session.begin_nested():
                if action == "toggle":
                    plan.is_active = not plan.is_active
                    await session.flush()
                    ok += 1
                elif action == "delete":
                    await delete_shop_plan(session, plan)
                    ok += 1
                else:
                    fail += 1
        except PlanDeleteBlocked as e:
            fail += 1
            if first_err is None:
                first_err = e.message
        except Exception:
            logger.debug("bulk shop plan %s failed id=%s", action, pid, exc_info=True)
            fail += 1
    if ok:
        await session.commit()
    return ok, fail, first_err


async def bulk_reseller_plan_action(
    session: AsyncSession,
    staff: dict,
    plan_ids: list[int],
    action: str,
) -> tuple[int, int, str | None]:
    from app.services.billing import sync_plan_billing_rate
    from app.services.plans_catalog import PlanDeleteBlocked, delete_reseller_plan

    ids = parse_bulk_ids(plan_ids)
    ok = fail = 0
    first_err: str | None = None
    for pid in ids:
        plan = await session.get(ResellerPlan, pid)
        if not plan:
            fail += 1
            continue
        try:
            async with session.begin_nested():
                if bool(getattr(plan, "is_system", False)):
                    raise PlanDeleteBlocked("پلن سیستمی («ظرفیت فعلی») قابل حذف یا خاموش‌کردن نیست")
                if action == "toggle":
                    plan.is_active = not plan.is_active
                    await sync_plan_billing_rate(session, plan)
                    await session.flush()
                    ok += 1
                elif action == "delete":
                    await delete_reseller_plan(session, plan)
                    ok += 1
                else:
                    fail += 1
        except PlanDeleteBlocked as e:
            fail += 1
            if first_err is None:
                first_err = e.message
        except Exception:
            logger.debug("bulk reseller plan %s failed id=%s", action, pid, exc_info=True)
            fail += 1
    if ok:
        await session.commit()
    return ok, fail, first_err


async def bulk_gift_code_toggle(
    session: AsyncSession,
    staff: dict,
    code_ids: list[int],
) -> tuple[int, int]:
    try:
        rid = gift_code_scope(staff)
    except PermissionError:
        return 0, len(parse_bulk_ids(code_ids))
    actor = actor_from_staff(staff, shop_id=rid)

    ids = parse_bulk_ids(code_ids)
    ok = fail = 0
    for cid in ids:
        row = await session.get(ChargeCode, cid)
        if not row:
            fail += 1
            continue
        if rid is None and row.reseller_id is not None:
            fail += 1
            continue
        if rid is not None and int(row.reseller_id or 0) != int(rid):
            fail += 1
            continue
        row.is_active = not bool(row.is_active)
        add_staff_action(session, actor, action="gift_code_toggle", target_type="gift_code", target_id=int(row.id))
        ok += 1
    if ok:
        await session.commit()
    return ok, fail


async def bulk_close_panel_tickets(
    session: AsyncSession,
    staff: dict,
    ticket_ids: list[int],
) -> tuple[int, int]:
    from app.services.panel_tickets import (
        PanelTicketStatus,
        can_access_panel_tickets,
        get_ticket,
        set_status,
    )

    if not can_access_panel_tickets(staff):
        return 0, len(parse_bulk_ids(ticket_ids))

    ids = parse_bulk_ids(ticket_ids)
    ok = fail = 0
    for tid in ids:
        try:
            ticket = await get_ticket(session, staff, tid, load_messages=False)
            if not ticket or ticket.status == PanelTicketStatus.CLOSED.value:
                fail += 1
                continue
            await set_status(session, staff, tid, status="closed")
            ok += 1
        except Exception:
            logger.debug("bulk close panel ticket failed id=%s", tid, exc_info=True)
            fail += 1
    if ok:
        await session.commit()
    return ok, fail


async def bulk_broadcast_delete(
    session: AsyncSession,
    log_ids: list[int],
) -> tuple[int, int]:
    """Owner bulk delete: platform rows only (``shop_id IS NULL``)."""
    from app.services.broadcast import delete_broadcast_log

    ids = parse_bulk_ids(log_ids)
    ok = fail = 0
    for lid in ids:
        try:
            if await delete_broadcast_log(session, lid, shop_id=None):
                ok += 1
            else:
                fail += 1
        except Exception:
            fail += 1
    return ok, fail

