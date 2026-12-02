/** Fixtures of the group-message tests: the page data the server sends and one history row. */

import type { BroadcastRow } from "../types";
import type { GroupMessageData } from "./types";

export const TOKEN = "a".repeat(32);

export function historyRow(patch: Partial<BroadcastRow> = {}): BroadcastRow {
  return {
    id: 5, created_at: "2026-05-01T10:00:00+00:00", audience_label: "همهٔ مشتریان", text_snippet: "سلام به همه", text_truncated: false,
    total: 10, ok_count: 9, fail_count: 1, review_count: 0, status: "done", status_label: "انجام شد", created_by: "owner1", is_active: false,
    has_buttons: false, scheduled_for: "", media_label: "", ...patch,
  };
}

export function pageData(patch: Partial<GroupMessageData> = {}): GroupMessageData {
  return {
    is_platform: false,
    page_path: "/shop-broadcast",
    segment_groups: [
      {
        key: "everyone", label: "همه",
        segments: [{ key: "all", label: "همه", hint: "همهٔ مشتریان فروشگاه", days: 0, filters: true }],
      },
      {
        key: "service", label: "سرویس",
        segments: [
          { key: "active", label: "سرویس فعال", hint: "حداقل یک سرویس قابل استفاده دارند", days: 0, filters: true },
          { key: "expiring", label: "نزدیک انقضا", hint: "سرویسشان تا چند روز دیگر تمام می‌شود", days: 3, filters: true },
        ],
      },
    ],
    days_min: 1,
    days_max: 365,
    audience_plans: [{ id: 11, name: "ماهانه" }],
    notice_allowed: false,
    recipient_limit: 5000,
    max_text: 4000,
    caption_max: 1000,
    send_days: [{ offset: 0, label: "امروز" }, { offset: 1, label: "فردا" }, { offset: 2, label: "۴ آذر" }],
    campaigns_href: "",
    history: [historyRow()],
    request_token: TOKEN,
    button_target_groups: [
      { label: "خرید", targets: [{ value: "shop", label: "خرید سرویس" }, { value: "plan", label: "یک پلن مشخص" }] },
      { label: "حساب", targets: [{ value: "wallet", label: "کیف پول" }] },
      { label: "سایر", targets: [{ value: "link", label: "لینک" }] },
    ],
    button_plans: [{ id: 11, name: "ماهانه" }],
    button_styles: [
      { value: "", label: "پیش‌فرض", tone: "default" },
      { value: "primary", label: "آبی", tone: "primary" },
      { value: "danger", label: "قرمز", tone: "danger" },
    ],
    button_max: 4,
    button_presets: [{ id: 3, name: "تمدید و پشتیبانی", buttons: [{ target: "shop", label: "تمدید", url: "", style: "primary", plan: null }, { target: "wallet", label: "", url: "", style: "", plan: null }] }],
    button_preset_limit: 30,
    ...patch,
  };
}
