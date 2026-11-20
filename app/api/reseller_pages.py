from __future__ import annotations

"""Reseller applications and shop management pages."""

import logging
import uuid
from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.spa_pages import spa_response
from app.db.models import BotUser, ResellerProfile, Role
from app.services.miniapp_shop import (
    PERMISSION as MINIAPP_PERMISSION,
    STATE_NO_PERMISSION,
    STATE_OPEN,
    STATE_PLATFORM_OFF,
    STATE_SETUP,
    STATE_SHOP_OFF,
)
from app.services.reseller_bots import schedule_shop_menu_sync
from app.services.shop_scope import ShopScopeError, assert_bot_user_in_scope
from app.services.reseller_panel_edit import load_shop
from app.services.reseller_panel_list import SHOP_FORBIDDEN, SHOP_OK, load_scoped_shop
from app.services.support_button import support_markup
from app.services.resellers import (
    DEFAULT_FEATURE_PERMS,
    FEATURE_PERMS,
    approve_application,
    format_credentials_message,
    get_application,
    get_reseller_panel_base_url,
    join_perms,
    normalize_feature_perms,
    notify_reseller_revoked,
    has_perm,
    parse_perms,
    provision_reseller,
    reject_application,
    revoke_reseller,
)

logger = logging.getLogger(__name__)


def _q(msg: str) -> str:
    return quote(str(msg), safe="")


def _redirect_reseller_edit(user_id: int, *, ok: str | None = None, err: str | None = None):
    """Return to list and reopen edit modal."""
    qs = [f"edit={int(user_id)}"]
    if err:
        qs.append(f"err={_q(err)}")
    elif ok:
        qs.append(f"ok={_q(ok)}")
    return RedirectResponse(f"/resellers?{'&'.join(qs)}", status_code=303)




# The shop's Mini App state as the platform owner reads it on the reseller page.
MINIAPP_STATUS_TEXT = {
    STATE_SETUP: "خاموش — راه‌اندازی ربات فروشگاه کامل نشده یا نماینده غیرفعال است",
    STATE_PLATFORM_OFF: "خاموش — «مینی‌اپ فروشگاه‌ها» در تنظیمات مینی‌اپ پلتفرم روشن نیست",
    STATE_NO_PERMISSION: "خاموش — دسترسی «مینی‌اپ فروشگاه برای مشتریان» در همین صفحه داده نشده است",
    STATE_SHOP_OFF: "خاموش — نماینده هنوز آن را در تنظیمات فروشگاه خود روشن نکرده است",
    STATE_OPEN: "فعال — مشتری‌ها از دکمهٔ «Open» ربات فروشگاه وارد می‌شوند",
}


def _shop_miniapp_may_open(profile: ResellerProfile) -> bool:
    """Whether the profile's own state lets its Mini App open (the platform and shop switches aside)."""
    return bool(profile.is_active and has_perm(profile, MINIAPP_PERMISSION))


def _resync_menu_if_miniapp_changed(profile: ResellerProfile, was_open: bool) -> None:
    """The shop bot's «Open» button follows the permission and the shop's active state."""
    if _shop_miniapp_may_open(profile) != was_open:
        schedule_shop_menu_sync([int(profile.id)])


def _feature_perms_from_form(form) -> str:
    selected = []
    for key, _ in FEATURE_PERMS:
        if form.get(f"perm_{key}"):
            selected.append(key)
    return normalize_feature_perms(join_perms(selected) or DEFAULT_FEATURE_PERMS)


def register_reseller_pages(app, *, render, require_admin, get_db, require_staff=None):
    staff_dep = require_staff or require_admin

    @app.get("/resellers", response_class=HTMLResponse)
    async def resellers_page(
        staff: dict = Depends(staff_dep),
        session: AsyncSession = Depends(get_db),
    ):
        from app.services.representative_unification import (
            RepresentativeUnifyError,
            assert_live_parent_for_child,
        )
        from fastapi import HTTPException

        try:
            await assert_live_parent_for_child(session, staff)
        except RepresentativeUnifyError:
            raise HTTPException(status_code=403, detail="forbidden") from None
        return spa_response("resellers")

    @app.post("/resellers/panel-url")
    async def reseller_panel_url_save(
        request: Request,
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ):
        from app.services.users import set_setting

        form = await request.form()
        bot_url = str(form.get("reseller_panel_base_url") or "").strip().rstrip("/")
        show_apply = "1" if str(form.get("show_reseller_apply") or "") in {
            "1", "on", "true", "yes"
        } else "0"
        await set_setting(session, "reseller_panel_base_url", bot_url)
        await set_setting(session, "show_reseller_apply", show_apply)
        return RedirectResponse(
            f"/resellers?ok={_q('تنظیمات نمایندگی ذخیره شد')}",
            status_code=303,
        )

    @app.post("/resellers")
    async def reseller_create(
        request: Request,
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ):
        form = await request.form()
        try:
            telegram_id = int(str(form.get("telegram_id") or "0"))
        except ValueError:
            return RedirectResponse(f"/resellers?err={_q('آیدی تلگرام نامعتبر')}", status_code=303)
        result = await session.execute(select(BotUser).where(BotUser.telegram_id == telegram_id))
        user = result.scalar_one_or_none()
        if not user:
            return RedirectResponse(
                f"/resellers?err={_q('کاربر با این آیدی در ربات پیدا نشد — اول باید استارت زده باشد')}",
                status_code=303,
            )
        perms = _feature_perms_from_form(form)
        from app.services.color_tags import apply_color_tag

        # Whitelist-only; form omission / junk → green (مطمئن).
        apply_color_tag(user, str(form.get("color_tag") or ""))
        panel_url = await get_reseller_panel_base_url(session)
        try:
            creds = await provision_reseller(
                session,
                user=user,
                web_permissions=perms,
                bot_permissions=perms,
                panel_base_url=panel_url,
            )
        except Exception as e:
            return RedirectResponse(f"/resellers?err={_q(str(e))}", status_code=303)

        try:
            from app.bot import create_bot

            bot = create_bot()
            try:
                await bot.send_message(
                    user.telegram_id,
                    format_credentials_message(creds),
                    parse_mode="HTML",
                )
            finally:
                await bot.session.close()
        except Exception:
            logger.debug("reseller_create: ignored failure", exc_info=True)
        return RedirectResponse(
            f"/resellers?ok={_q('نماینده فعال شد — اطلاعات ورود وب‌پنل ارسال شد')}",
            status_code=303,
        )

    @app.post("/resellers/create-child")
    async def reseller_create_child(
        request: Request,
        staff: dict = Depends(staff_dep),
        session: AsyncSession = Depends(get_db),
    ):
        from app.services.platform_identity import is_explicit_owner_staff
        from app.services.principal_child_provisioning import (
            ChildProvisionError,
            Level2ProvisionRequest,
            provision_level2_child,
        )
        from app.services.representative_unification import (
            RepresentativeUnifyError,
            assert_live_parent_for_child,
        )
        from fastapi import HTTPException

        if is_explicit_owner_staff(staff):
            raise HTTPException(status_code=403, detail="forbidden")
        try:
            await assert_live_parent_for_child(session, staff)
        except RepresentativeUnifyError:
            raise HTTPException(status_code=403, detail="forbidden") from None
        form = await request.form()
        _ = form.get("parent_id")
        _ = form.get("depth")
        _ = form.get("principal_id")
        _ = form.get("reseller_profile_id")
        try:
            role_raw = str(form.get("pg_role_id") or "").strip()
            await provision_level2_child(
                session,
                staff,
                Level2ProvisionRequest(
                    pg_username=str(form.get("pg_username") or ""),
                    pg_password=str(form.get("pg_password") or ""),
                    pg_role_id=int(role_raw) if role_raw.isdigit() else None,
                    idempotency_key=str(form.get("idempotency_key") or "")
                    or f"web-child-{uuid.uuid4()}",
                    note=str(form.get("note") or "") or None,
                    parent_id=form.get("parent_id"),
                    depth=form.get("depth"),
                ),
            )
            # Provisioning only flushes; without this the new principal vanished with the session
            # while its PasarGuard admin already existed.
            await session.commit()
        except ChildProvisionError as exc:
            return RedirectResponse(f"/resellers?err={_q(exc.message)}", status_code=303)
        except Exception:
            return RedirectResponse(
                f"/resellers?err={_q('ساخت نماینده ناموفق بود')}",
                status_code=303,
            )
        return RedirectResponse(
            f"/resellers?ok={_q('نماینده ساخته شد')}",
            status_code=303,
        )

    @app.get("/resellers/{user_id}/edit", response_class=HTMLResponse)
    async def reseller_edit_page(
        user_id: int,
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ):
        if await load_shop(session, user_id) is None:
            return RedirectResponse(f"/resellers?err={_q('نماینده یافت نشد')}", status_code=303)
        return spa_response("resellers/edit")

    @app.get("/resellers/{user_id}/color-tag", response_class=HTMLResponse)
    async def reseller_color_tag_page(
        user_id: int,
        staff: dict = Depends(staff_dep),
        session: AsyncSession = Depends(get_db),
    ):
        from app.services.representative_unification import (
            RepresentativeUnifyError,
            assert_live_parent_for_child,
        )
        from fastapi import HTTPException

        # Same live-parent gate as GET /resellers (no weaker color-tag bypass).
        try:
            await assert_live_parent_for_child(session, staff)
        except RepresentativeUnifyError:
            raise HTTPException(status_code=403, detail="forbidden") from None

        user, _profile, status = await load_scoped_shop(session, staff, user_id)
        if status == SHOP_FORBIDDEN:
            raise HTTPException(status_code=403, detail="forbidden")
        if status != SHOP_OK or user is None:
            return RedirectResponse(f"/resellers?err={_q('نماینده یافت نشد')}", status_code=303)
        # The risk-tag picker is a dialog of the list page, not a page of its own.
        return RedirectResponse("/resellers", status_code=303)

    @app.post("/resellers/{user_id}/color-tag")
    async def reseller_color_tag_save(
        user_id: int,
        request: Request,
        staff: dict = Depends(staff_dep),
        session: AsyncSession = Depends(get_db),
    ):
        """Set color tag on a reseller BotUser within actor scope."""
        from app.services.color_tags import apply_color_tag
        from app.services.platform_identity import is_explicit_owner_staff
        from app.services.representative_unification import (
            RepresentativeUnifyError,
            assert_live_parent_for_child,
        )
        from fastapi import HTTPException

        # Same live-parent gate as GET /resellers (no weaker color-tag bypass).
        try:
            await assert_live_parent_for_child(session, staff)
        except RepresentativeUnifyError:
            raise HTTPException(status_code=403, detail="forbidden") from None

        form = await request.form()
        user, _profile, status = await load_scoped_shop(session, staff, user_id)
        if status == SHOP_FORBIDDEN:
            return RedirectResponse("/home", status_code=303)
        if status != SHOP_OK or user is None:
            return RedirectResponse(f"/resellers?err={_q('نماینده یافت نشد')}", status_code=303)
        apply_color_tag(user, str(form.get("color_tag") or ""))
        await session.commit()
        referer = str(request.headers.get("referer") or "")
        if is_explicit_owner_staff(staff) and "/edit" in referer:
            return _redirect_reseller_edit(user_id, ok="تگ ریسک ذخیره شد")
        return RedirectResponse(
            f"/resellers?ok={_q('تگ ریسک ذخیره شد')}",
            status_code=303,
        )
    @app.post("/resellers/{user_id}/edit")
    async def reseller_edit_save(
        user_id: int,
        request: Request,
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ):
        form = await request.form()
        user = await session.get(BotUser, user_id)
        profile = (
            await session.execute(select(ResellerProfile).where(ResellerProfile.user_id == user_id))
        ).scalar_one_or_none()
        if not user or not profile:
            return RedirectResponse(f"/resellers?err={_q('نماینده یافت نشد')}", status_code=303)
        perms = _feature_perms_from_form(form)
        miniapp_before = _shop_miniapp_may_open(profile)
        was_active = bool(profile.is_active)
        profile.web_permissions = perms
        profile.bot_permissions = perms  # must stay identical
        profile.can_approve_receipts = "payments" in parse_perms(perms)
        profile.is_active = bool(form.get("is_active"))
        from app.services.reseller_access import normalize_telegram_ids_csv

        profile.bot_admin_ids = normalize_telegram_ids_csv(
            str(form.get("bot_admin_ids") or "").strip() or None
        )
        new_pass = str(form.get("web_password") or "").strip()
        if new_pass:
            from app.services.resellers import apply_reseller_panel_password
            from app.services.web_auth import validate_password_strength

            ok, perr = validate_password_strength(new_pass)
            if not ok:
                return _redirect_reseller_edit(user_id, err=perr)
            try:
                apply_reseller_panel_password(profile, new_pass)
            except ValueError as e:
                return _redirect_reseller_edit(user_id, err=str(e))
            if profile.web_username and not profile.setup_completed_at:
                profile.setup_completed_at = datetime.now(timezone.utc)
        user.role = Role.RESELLER.value if profile.is_active else Role.USER.value
        await session.commit()
        if was_active != bool(profile.is_active):
            from app.services.reseller_bots import sync_reseller_bot_runtime

            await sync_reseller_bot_runtime(profile)
        _resync_menu_if_miniapp_changed(profile, miniapp_before)
        return _redirect_reseller_edit(user_id, ok='ذخیره شد')

    @app.post("/resellers/{user_id}/billing-topup")
    async def reseller_billing_topup(
        user_id: int,
        request: Request,
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ):
        """Manual increase or decrease of a reseller wallet, Super Admin only."""
        from app.services.bot_user_admin import parse_admin_wallet_amount, parse_admin_wallet_mode
        from app.services.reseller_wallet import adjust_reseller_wallet, schedule_followups

        user = await session.get(BotUser, user_id)
        if user is None or await session.scalar(
            select(ResellerProfile.id).where(ResellerProfile.user_id == user_id)
        ) is None:
            return RedirectResponse(f"/resellers?err={_q('نماینده یافت نشد')}", status_code=303)
        form = await request.form()
        note = str(form.get("note") or "").strip()
        try:
            amount = parse_admin_wallet_amount(str(form.get("amount") or "").replace(",", ""))
            # Forms from before the decrease button carry no mode: they were always a charge.
            mode = parse_admin_wallet_mode(str(form.get("mode") or "credit"))
        except ValueError as e:
            return _redirect_reseller_edit(user_id, err=str(e))
        nonce = str(form.get("nonce") or "").strip()
        if len(nonce) < 8:
            return _redirect_reseller_edit(user_id, err='فرم شارژ منقضی شده — صفحه را تازه کنید')
        actor = str(staff.get("username") or staff.get("role") or "admin")
        # The charge key keeps its earlier format so a form opened before the update stays a no-op.
        key = (
            f"manual:{user_id}:{amount}:{note}:{actor}:{nonce}"
            if mode == "credit"
            else f"manual-debit:{user_id}:{amount}:{note}:{actor}:{nonce}"
        )
        try:
            change = await adjust_reseller_wallet(
                session, user, amount, mode=mode, actor=actor, note=note, idempotency_key=key
            )
        except ValueError as e:
            return _redirect_reseller_edit(user_id, err=str(e))
        schedule_followups(change)
        if mode == "credit":
            return _redirect_reseller_edit(user_id, ok=f'شارژ کیف پول به مبلغ {amount:,} تومان ثبت شد')
        return _redirect_reseller_edit(user_id, ok=f'از کیف پول {amount:,} تومان کسر شد')

    @app.post("/resellers/{user_id}/delete")
    async def reseller_delete(
        user_id: int,
        request: Request,
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ):
        form = await request.form()
        from app.services.delete_reason import delete_reason_too_short, extract_delete_reason

        reason = extract_delete_reason(form)
        if delete_reason_too_short(reason):
            return RedirectResponse(
                f"/resellers?err={_q('علت حذف نمایندگی الزامی است (حداقل ۳ کاراکتر)')}",
                status_code=303,
            )
        try:
            info = await revoke_reseller(session, user_id, reason=reason)
        except ValueError as e:
            return RedirectResponse(f"/resellers?err={_q(str(e))}", status_code=303)
        except Exception as e:
            from app.services.users import friendly_user_delete_error

            return RedirectResponse(
                f"/resellers?err={_q(friendly_user_delete_error(e))}", status_code=303
            )
        from app.services.notifications import actor_label_from_staff

        user = await session.get(BotUser, user_id)
        notified = False
        if user:
            notified = await notify_reseller_revoked(
                int(info["telegram_id"]),
                reason,
                session=session,
                user=user,
                actor=actor_label_from_staff(staff),
            )
        else:
            notified = await notify_reseller_revoked(int(info["telegram_id"]), reason)
        label = info.get("telegram_id") or user_id
        note = " — پیام علت ارسال شد" if notified else " — پیام تلگرام ارسال نشد"
        return RedirectResponse(
            f"/resellers?ok={_q(f'نمایندگی {label} حذف شد{note}')}",
            status_code=303,
        )

    @app.post("/resellers/{user_id}/role")
    async def reseller_set_role(
        user_id: int,
        request: Request,
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ):
        form = await request.form()
        role = str(form.get("role") or "").strip()
        user = await session.get(BotUser, user_id)
        profile = (
            await session.execute(select(ResellerProfile).where(ResellerProfile.user_id == user_id))
        ).scalar_one_or_none()
        if not user or not profile:
            return RedirectResponse(f"/resellers?err={_q('نماینده یافت نشد')}", status_code=303)
        if role not in {Role.USER.value, Role.RESELLER.value, Role.ADMIN.value}:
            return RedirectResponse(f"/resellers?err={_q('نقش نامعتبر')}", status_code=303)

        reason = str(form.get("reason") or "").strip()
        # Reason is optional for role demotion; required only on explicit delete endpoints.

        if role == Role.USER.value:
            try:
                info = await revoke_reseller(session, user_id, reason=reason)
            except ValueError as e:
                return RedirectResponse(f"/resellers?err={_q(str(e))}", status_code=303)
            except Exception as e:
                from app.services.users import friendly_user_delete_error

                return RedirectResponse(
                    f"/resellers?err={_q(friendly_user_delete_error(e))}", status_code=303
                )
            from app.services.notifications import actor_label_from_staff

            user = await session.get(BotUser, user_id)
            if user:
                await notify_reseller_revoked(
                    int(info["telegram_id"]),
                    reason,
                    session=session,
                    user=user,
                    actor=actor_label_from_staff(staff),
                )
            else:
                await notify_reseller_revoked(int(info["telegram_id"]), reason)
            return RedirectResponse(
                f"/resellers?ok={_q('نقش به کاربر عادی تغییر کرد و اطلاع داده شد')}",
                status_code=303,
            )

        if role == Role.ADMIN.value:
            from app.services.notifications import actor_label_from_staff, notify_account_edit

            old_role = user.role
            profile.is_active = False
            user.role = Role.ADMIN.value
            await session.commit()
            from app.services.reseller_bots import sync_reseller_bot_runtime

            await sync_reseller_bot_runtime(profile)
            await notify_account_edit(
                session,
                user=user,
                event="role",
                reason=reason,
                old_role=old_role,
                new_role=Role.ADMIN.value,
                actor=actor_label_from_staff(staff),
            )
            return RedirectResponse(
                f"/resellers?ok={_q('نقش به مدیر تغییر کرد (پروفایل نماینده غیرفعال شد)')}",
                status_code=303,
            )

        # reseller
        from app.services.notifications import actor_label_from_staff, notify_account_edit

        old_role = user.role
        profile.is_active = True
        user.role = Role.RESELLER.value
        await session.commit()
        from app.services.reseller_bots import sync_reseller_bot_runtime

        await sync_reseller_bot_runtime(profile)
        await notify_account_edit(
            session,
            user=user,
            event="role",
            reason=reason,
            old_role=old_role,
            new_role=Role.RESELLER.value,
            actor=actor_label_from_staff(staff),
        )
        return RedirectResponse(
            f"/resellers?edit={int(user_id)}&ok={_q('نقش نماینده فعال شد')}",
            status_code=303,
        )

    @app.post("/resellers/{user_id}/delete-user")
    async def reseller_delete_user(
        user_id: int,
        request: Request,
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ):
        """Full bot-user delete from resellers tab (same cascade as /users delete)."""
        form = await request.form()
        from app.services.delete_reason import delete_reason_too_short, extract_delete_reason

        reason = extract_delete_reason(form)
        if delete_reason_too_short(reason):
            return RedirectResponse(
                f"/resellers?err={_q('علت حذف کاربر الزامی است')}",
                status_code=303,
            )
        from app.services.users import delete_bot_user, friendly_user_delete_error
        from app.services.notifications import actor_label_from_staff, notify_account_edit

        # Notify before delete while telegram_id still available
        user = await session.get(BotUser, user_id)
        if not user:
            return RedirectResponse(f"/resellers?err={_q('کاربر یافت نشد')}", status_code=303)
        try:
            assert_bot_user_in_scope(staff, user)
        except ShopScopeError as e:
            return RedirectResponse(f"/resellers?err={_q(e.message)}", status_code=303)
        try:
            await notify_account_edit(
                session,
                user=user,
                event="user_delete",
                reason=reason,
                actor=actor_label_from_staff(staff),
            )
            info = await delete_bot_user(
                session,
                user_id,
                actor_user_id=staff.get("bot_user_id"),
            )
        except ValueError as e:
            return RedirectResponse(f"/resellers?err={_q(str(e))}", status_code=303)
        except Exception as e:
            return RedirectResponse(
                f"/resellers?err={_q(friendly_user_delete_error(e))}", status_code=303
            )
        label = info.get("name") or info.get("telegram_id")
        return RedirectResponse(
            f"/resellers?ok={_q(f'کاربر {label} کامل حذف شد')}",
            status_code=303,
        )

    # ---- applications ----
    @app.get("/resellers/applications", response_class=HTMLResponse)
    async def reseller_apps_page(staff: dict = Depends(require_admin)):
        return spa_response("resellers/applications")

    @app.post("/resellers/applications/{app_id}/approve")
    async def reseller_app_approve(
        app_id: int,
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ):
        app = await get_application(session, app_id)
        if not app:
            return RedirectResponse(f"/resellers/applications?err={_q('یافت نشد')}", status_code=303)
        try:
            creds = await approve_application(
                session,
                app,
                reviewer_tg=0,
                panel_base_url=await get_reseller_panel_base_url(session),
            )
            user = await session.get(BotUser, app.user_id)
            if user:
                from app.bot import create_bot

                bot = create_bot()
                try:
                    await bot.send_message(
                        user.telegram_id,
                        format_credentials_message(creds),
                        parse_mode="HTML",
                    )
                finally:
                    await bot.session.close()
        except Exception as e:
            return RedirectResponse(
                f"/resellers/applications?err={_q(str(e))}", status_code=303
            )
        return RedirectResponse(
            f"/resellers/applications?ok={_q('تأیید شد — اطلاعات ورود ارسال شد')}",
            status_code=303,
        )

    @app.post("/resellers/applications/{app_id}/reject")
    async def reseller_app_reject(
        app_id: int,
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ):
        app = await get_application(session, app_id)
        if not app:
            return RedirectResponse(f"/resellers/applications?err={_q('یافت نشد')}", status_code=303)
        try:
            await reject_application(session, app, reviewer_tg=0)
            user = await session.get(BotUser, app.user_id)
            if user:
                from app.bot import create_bot

                bot = create_bot()
                try:
                    await bot.send_message(
                        user.telegram_id,
                        "❌ درخواست نمایندگی شما رد شد.\nدر صورت نیاز با پشتیبانی در ارتباط باشید.",
                        reply_markup=support_markup(),
                    )
                finally:
                    await bot.session.close()
        except Exception as e:
            return RedirectResponse(
                f"/resellers/applications?err={_q(str(e))}", status_code=303
            )
        return RedirectResponse(f"/resellers/applications?ok={_q('رد شد')}", status_code=303)
