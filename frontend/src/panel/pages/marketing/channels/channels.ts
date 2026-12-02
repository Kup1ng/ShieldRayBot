/** Channel pages: the routes they answer on, the forms they post and how statuses read. */

import { followLocation, stashFlash } from "../../../core/actions";
import type { ActionResult } from "../../../core/api";
import type { ChipColor } from "../../../core/format";
import { appendButtonFields } from "../../messageButtons/buttonRows";
import type { ButtonRow } from "../../messageButtons/types";
import { appendSchedule, type Schedule } from "../groupMessage/schedule";
import type { ChannelStatus, PostStatus } from "./types";

/** Telegram's limit for a text post (app/services/broadcast_queue.py MAX_TEXT_LENGTH). */
export const POST_TEXT_MAX = 4000;
/** The owner's pages and a shop's differ only in this prefix. */
export const OWNER_BASE = "/channels";
export const SHOP_BASE = "/shop-channels";
const API = "/api/panel";
/** The detail page scrolls to its automatic-buttons section for this address fragment. */
export const AUTO_ANCHOR = "channel-auto";

export type ChannelRoute = { base: string; channelId: number | null; postId: number | null };

const ROUTE = /^(\/(?:shop-)?channels)(?:\/posts\/(\d{1,12})|\/(\d{1,12}))?$/;

/** Which page address this is: the list, one channel or one post, for the owner or for a shop. */
export function parseChannelRoute(path: string): ChannelRoute | null {
  const match = ROUTE.exec(path.replace(/\/+$/, ""));
  if (!match) return null;
  const [, base, post, channel] = match;
  return { base, postId: post ? Number(post) : null, channelId: channel ? Number(channel) : null };
}

export function listDataPath(base: string): string {
  return `${API}${base}`;
}

export function channelDataPath(base: string, id: number): string {
  return `${API}${base}/${id}`;
}

export function postDataPath(base: string, id: number): string {
  return `${API}${base}/posts/${id}`;
}

/** Page addresses are built from the server's `page_path`, which only ever names one of the two bases. */
export function channelPage(pagePath: string, id: number): string {
  return `${pagePath}/${id}`;
}

export function postPage(pagePath: string, id: number): string {
  return `${pagePath}/posts/${id}`;
}

/** Only an absolute http(s) link may reach an `href` or a new window. */
export function safeWebUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : null;
  } catch {
    return null;
  }
}

export const CHANNEL_CHIP: Record<ChannelStatus, ChipColor> = { active: "success", pending: "warning", inactive: "default" };

export const POST_CHIP: Record<PostStatus, ChipColor> = {
  scheduled: "accent",
  sending: "warning",
  sent: "success",
  review: "warning",
  failed: "danger",
  removed: "default",
  cancelled: "default",
};

/** A channel the staff member can publish to now. */
export function isPostable(channel: { status: string; can_post: boolean }): boolean {
  return channel.status === "active" && channel.can_post;
}

export type PublishDraft = {
  channelId: string;
  text: string;
  token: string;
  rows: readonly ButtonRow[];
  media?: File | null;
  /** null publishes now. */
  schedule?: Schedule | null;
};

/** One publish as the server's form: channel, text, the repeat-safe token, `btn_*` rows, media and schedule. */
export function buildPublishForm({ channelId, text, token, rows, media, schedule }: PublishDraft): FormData {
  const form = new FormData();
  form.append("channel_id", channelId);
  form.append("text", text);
  form.append("request_token", token);
  appendButtonFields(form, rows);
  if (media) form.append("media", media);
  appendSchedule(form, schedule ?? null);
  return form;
}

/** Buttons for a post already in a channel: its t.me link and the rows. */
export function buildAttachForm(postLink: string, rows: readonly ButtonRow[]): FormData {
  const form = new FormData();
  form.append("post_link", postLink.trim());
  appendButtonFields(form, rows);
  return form;
}

/** The rows alone (a post's buttons). */
export function buildRowsForm(rows: readonly ButtonRow[]): FormData {
  const form = new FormData();
  appendButtonFields(form, rows);
  return form;
}

/** The automatic buttons: the rows always travel, `auto_enabled` only when the switch is on. */
export function buildAutoForm(enabled: boolean, rows: readonly ButtonRow[]): FormData {
  const form = buildRowsForm(rows);
  if (enabled) form.append("auto_enabled", "1");
  return form;
}

/** The address a handler redirected to, without its `?ok=` / `?err=` (the toast has been shown already). */
export function pathOnly(location: string | undefined): string | undefined {
  return location ? location.split("?")[0] : undefined;
}

/** Moves on to the page a handler answered with, carrying its message over as the next page's toast. */
export function leaveWith(result: ActionResult | null): void {
  if (!result?.ok || !result.location) return;
  if (result.message) stashFlash(result.message);
  followLocation(pathOnly(result.location));
}
