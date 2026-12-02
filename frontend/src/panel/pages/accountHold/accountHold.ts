/** «غیرفعال‌سازی کامل»: labels, the post paths and the two actions shared by the customer and reseller screens. */

import { run, type Ask } from "../../core/actions";
import type { ChipColor } from "../../core/format";
import type { ReasonRequest } from "../users/ReasonDialog";
import type { HoldKind, HoldOp, HoldStatus, HoldTarget } from "./types";

export const DISABLE_LABEL = "غیرفعال‌سازی کامل";
export const ENABLE_LABEL = "فعال‌سازی دوباره";
/** The server accepts 255 characters (app/services/account_holds.py REASON_MAX). */
export const REASON_MAX = 255;
/** Shown under the reseller's «فعال» switch while the hold keeps the shop off. */
export const SHOP_SWITCH_LOCKED = "با «غیرفعال‌سازی کامل» خاموش است و تا «فعال‌سازی دوباره» از فهرست نمایندگان روشن نمی‌شود";

export const STATUS_CHIPS: Record<HoldStatus, { label: string; color: ChipColor }> = {
  applying: { label: "در حال خاموش شدن", color: "warning" },
  held: { label: "غیرفعال کامل", color: "danger" },
  releasing: { label: "در حال فعال‌سازی", color: "warning" },
};

/** The page a hold is posted to. */
export function holdPath(kind: HoldKind, id: number): string {
  return kind === "shop" ? `/resellers/${id}/account-hold` : `/users/${id}/account-hold`;
}

export function holdChip(status: string | null | undefined): { label: string; color: ChipColor } | null {
  return status && status in STATUS_CHIPS ? STATUS_CHIPS[status as HoldStatus] : null;
}

function disableText({ kind, name }: HoldTarget): string {
  const who = name ? `«${name}»` : kind === "shop" ? "این نماینده" : "این حساب";
  if (kind === "shop") {
    return `${who}، ربات فروشگاهش و همهٔ سرویس‌هایی که فروخته همین حالا خاموش می‌شوند. سرویس‌هایی که از قبل خاموش بودند با «${ENABLE_LABEL}» هم روشن نمی‌شوند. علت ثبت می‌شود.`;
  }
  return `${who} و همهٔ سرویس‌هایش همین حالا خاموش می‌شوند. سرویس‌هایی که از قبل خاموش بودند با «${ENABLE_LABEL}» هم روشن نمی‌شوند. علت ثبت می‌شود.`;
}

/** The reason dialog of a disable: what will happen, a required reason, and the post. */
export function disableRequest(target: HoldTarget, refresh: () => void): ReasonRequest {
  return {
    title: DISABLE_LABEL,
    message: disableText(target),
    confirmLabel: DISABLE_LABEL,
    reasonLabel: "علت غیرفعال‌سازی",
    tone: "danger",
    maxLength: REASON_MAX,
    onConfirm: async (reason) => {
      await run(holdPath(target.kind, target.id), { action: "disable", reason }, { refresh });
    },
  };
}

function enableAsk({ kind }: HoldTarget): Ask {
  return {
    title: ENABLE_LABEL,
    text:
      kind === "shop"
        ? "ربات فروشگاه و سرویس‌هایی که با غیرفعال‌سازی خاموش شده بودند دوباره روشن می‌شوند؛ سرویس‌هایی که از قبل خاموش بودند همان‌طور می‌مانند."
        : "سرویس‌هایی که با غیرفعال‌سازی خاموش شده بودند دوباره روشن می‌شوند؛ سرویس‌هایی که از قبل خاموش بودند همان‌طور می‌مانند.",
    confirmLabel: ENABLE_LABEL,
  };
}

/** Releases the hold after a confirmation. */
export function enableHold(target: HoldTarget, refresh: () => void): Promise<unknown> {
  return run(holdPath(target.kind, target.id), { action: "enable" }, { ask: enableAsk(target), refresh });
}

/** One of a row's `account_hold_ops` as the menu entry that starts it. */
export function holdMenuEntry(op: HoldOp): { id: "hold_disable" | "hold_enable"; label: string; icon: string; danger: boolean } {
  return op === "disable"
    ? { id: "hold_disable", label: DISABLE_LABEL, icon: "solar:lock-linear", danger: true }
    : { id: "hold_enable", label: ENABLE_LABEL, icon: "solar:lock-unlocked-linear", danger: false };
}
