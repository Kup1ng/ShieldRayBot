import { fa } from "../../core/format";
import { panelPath } from "./format";
import type { InboxData } from "./types";

export type InboxAlert = {
  /** The key /inbox/dismiss expects. */
  key: string;
  entity: string;
  status: "warning" | "danger";
  title: string;
  detail: string;
  action: { label: string; href: string; primary?: boolean };
};

/** The notification rows of the inbox, in the order the old page showed them (the work queue is separate). */
export function inboxAlerts(data: InboxData): InboxAlert[] {
  const rows: InboxAlert[] = [];
  if (data.update) {
    rows.push({
      key: "update",
      entity: "",
      status: "warning",
      title: `نسخه ${data.update.remote_version} منتشر شده`,
      detail: `نسخه فعلی شما ${data.update.version} است.`,
      action: { label: "آپدیت", href: "/settings?tab=update", primary: true },
    });
  }
  if (data.ticket_alert) {
    rows.push({
      key: "ticket_alert",
      entity: data.ticket_alert.entity_id,
      status: "warning",
      title: data.ticket_alert.title,
      detail: data.ticket_alert.detail,
      action: { label: "مشاهده", href: data.ticket_alert.href },
    });
  }
  if (data.shop_maintenance) {
    rows.push({
      key: "shop_maintenance",
      entity: "",
      status: "warning",
      title: "فروشگاه در حالت تعمیرات است",
      detail: "خرید جدید برای کاربران بسته است.",
      action: { label: "تنظیمات", href: "/finance?tab=orders&settings=payment" },
    });
  }
  const alertsOffHref = panelPath(data.customer_alerts_off);
  if (alertsOffHref) {
    rows.push({
      key: "customer_alerts_off",
      entity: "",
      status: "warning",
      title: "هشدار کمبود سرویس برای مشتری‌ها خاموش است",
      detail: "مشتری پیش از تمام شدن زمان یا حجم سرویسش پیامی نمی‌گیرد. اگر نمی‌خواهید روشنش کنید، این اعلان را پنهان کنید.",
      action: { label: "روشن کردن هشدار", href: alertsOffHref },
    });
  }
  return rows;
}

/** The heading and sentence of the hidden-alerts card. */
export function hiddenCopy(data: Pick<InboxData, "hidden_count" | "has_items">): { title: string; hint: string } {
  if (data.hidden_count) {
    return { title: `${fa(data.hidden_count)} اعلان مخفی شده`, hint: "با بازنشانی، همه اعلان‌های مخفی‌شده دوباره نمایش داده می‌شوند." };
  }
  if (!data.has_items) {
    return { title: "اعلانی برای نمایش نیست", hint: "اگر قبلاً اعلان‌ها را مخفی کرده‌اید، با بازنشانی می‌توانید آن‌ها را ببینید." };
  }
  return { title: "مدیریت اعلان‌های مخفی", hint: "اگر اعلانی را اشتباه مخفی کرده‌اید، از این دکمه استفاده کنید." };
}
