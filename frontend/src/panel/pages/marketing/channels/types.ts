/** /api/panel/channels and /api/panel/shop-channels (app/api/channel_pages.py, channel_detail_pages.py). */

import type { ButtonEditorData, PresetButton } from "../../messageButtons/types";
import type { SendDay } from "../groupMessage/types";

export type ChannelStatus = "active" | "pending" | "inactive";
export type ButtonMode = "link" | "tap";
export type PostStatus = "scheduled" | "sending" | "sent" | "review" | "failed" | "removed" | "cancelled";

export type ChannelRow = {
  id: number;
  title: string;
  username: string;
  /** The public t.me link; "" for a private channel. */
  url: string;
  status: ChannelStatus;
  status_label: string;
  can_post: boolean;
  can_edit: boolean;
  auto_enabled: boolean;
  auto_count: number;
  button_mode: ButtonMode;
  button_mode_label: string;
  checked_at: string | null;
  created_at: string | null;
};

export type ModeOption = { value: ButtonMode; label: string; hint: string };

export type PostStats = { visitors: number; new_people: number; buyers: number; orders: number; taps: number; tappers: number };

export type PostRow = {
  id: number;
  channel_id: number;
  channel_title: string;
  kind: string;
  kind_label: string;
  status: PostStatus;
  status_label: string;
  /** A fixed safe reason, "" when there is none. */
  error_message: string;
  /** Sent by forwarding the staff member's own message from the bot chat. */
  forwarded: boolean;
  text_snippet: string;
  text_truncated: boolean;
  media_label: string;
  button_count: number;
  button_mode: ButtonMode;
  message_id: number | null;
  /** The post's t.me link; "" when it has none. */
  link: string;
  created_at: string | null;
  sent_at: string | null;
  scheduled_for: string;
  stats: PostStats;
};

type EditorFields = ButtonEditorData & { page_path: string };

export type ChannelsData = EditorFields & {
  is_platform: boolean;
  bot_username: string;
  group_message_href: string;
  caption_max: number;
  premium_emoji_note: string;
  request_token: string;
  mode_options: ModeOption[];
  send_days: SendDay[];
  channels: ChannelRow[];
  history: PostRow[];
};

export type ChannelDetailData = EditorFields & {
  channel: ChannelRow;
  mode_options: ModeOption[];
  auto_buttons: PresetButton[];
  history: PostRow[];
};

export type PostDetail = PostRow & {
  /** The post's text as plain text. */
  text: string;
  buttons: PresetButton[];
  can_edit_buttons: boolean;
  can_clear_buttons: boolean;
  can_cancel: boolean;
};

export type PostDetailData = EditorFields & { post: PostDetail };
