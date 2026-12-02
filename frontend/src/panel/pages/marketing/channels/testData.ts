/** Fixtures of the channel page tests: the JSON the server sends. */

import type { ChannelDetailData, ChannelRow, ChannelsData, PostDetailData, PostRow } from "./types";

export const TOKEN = "b".repeat(32);

export function channel(patch: Partial<ChannelRow> = {}): ChannelRow {
  return {
    id: 4, title: "کانال فروش", username: "sale_channel", url: "https://t.me/sale_channel", status: "active", status_label: "فعال",
    can_post: true, can_edit: true, auto_enabled: false, auto_count: 0, button_mode: "link", button_mode_label: "قابل فوروارد",
    checked_at: "2026-05-01T10:00:00+00:00", created_at: "2026-04-01T10:00:00+00:00", ...patch,
  };
}

export function post(patch: Partial<PostRow> = {}): PostRow {
  return {
    id: 21, channel_id: 4, channel_title: "کانال فروش", kind: "post", kind_label: "پست", status: "sent", status_label: "منتشر شد",
    error_message: "", forwarded: false, text_snippet: "تخفیف ویژهٔ امشب", text_truncated: false, media_label: "", button_count: 2,
    button_mode: "link", message_id: 77, link: "https://t.me/sale_channel/77", created_at: "2026-05-01T10:00:00+00:00",
    sent_at: "2026-05-01T10:00:05+00:00", scheduled_for: "",
    stats: { visitors: 12, new_people: 3, buyers: 1, orders: 2, taps: 40, tappers: 9 }, ...patch,
  };
}

const EDITOR = {
  page_path: "/shop-channels",
  button_target_groups: [
    { label: "خرید", targets: [{ value: "shop", label: "خرید سرویس" }, { value: "plan", label: "یک پلن مشخص" }] },
    { label: "سایر", targets: [{ value: "link", label: "لینک" }] },
  ],
  button_styles: [
    { value: "", label: "پیش‌فرض", tone: "default" as const },
    { value: "primary", label: "آبی", tone: "primary" as const },
  ],
  button_max: 4,
  button_presets: [],
  button_preset_limit: 30,
  button_plans: [{ id: 11, name: "ماهانه" }],
};

const MODES = [
  { value: "link" as const, label: "قابل فوروارد", hint: "دکمه‌ها لینک ربات‌اند." },
  { value: "tap" as const, label: "آمار دقیق لمس", hint: "هر لمس شمرده می‌شود." },
];

export function listData(patch: Partial<ChannelsData> = {}): ChannelsData {
  return {
    ...EDITOR,
    is_platform: false,
    bot_username: "shop_bot",
    group_message_href: "/shop-broadcast",
    caption_max: 1000,
    premium_emoji_note: "تلگرام ایموجی پریمیوم پستی را که ربات می‌فرستد نمایش نمی‌دهد.",
    request_token: TOKEN,
    mode_options: MODES,
    send_days: [{ offset: 0, label: "امروز" }, { offset: 1, label: "فردا" }],
    channels: [channel()],
    history: [post()],
    ...patch,
  };
}

export function detailData(patch: Partial<ChannelDetailData> = {}): ChannelDetailData {
  return {
    ...EDITOR,
    channel: channel(),
    mode_options: MODES,
    auto_buttons: [{ target: "shop", label: "خرید", url: "", style: "primary", plan: null }],
    history: [post()],
    ...patch,
  };
}

export function postData(patch: Partial<PostDetailData["post"]> = {}): PostDetailData {
  return {
    ...EDITOR,
    post: {
      ...post(), text: "تخفیف ویژهٔ امشب\nفقط تا فردا", can_edit_buttons: true, can_clear_buttons: true, can_cancel: false,
      buttons: [{ target: "shop", label: "خرید", url: "", style: "", plan: null }], ...patch,
    },
  };
}
