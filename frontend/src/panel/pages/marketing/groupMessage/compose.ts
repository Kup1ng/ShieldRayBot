/** The group-message form: its idempotency key and the fields one send posts. */

import { appendButtonFields } from "../../messageButtons/buttonRows";
import type { ButtonRow } from "../../messageButtons/types";
import { audienceParams } from "./audience";
import { appendSchedule, type Schedule } from "./schedule";
import type { AudienceDraft, GroupMessageData } from "./types";

const REQUEST_KEY_BYTES = 16;

/** A fresh idempotency key (32 lowercase hex characters, the shape the server accepts). */
export function newRequestKey(): string {
  const bytes = new Uint8Array(REQUEST_KEY_BYTES);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export type Composition = {
  text: string;
  token: string;
  audience: AudienceDraft;
  rows: readonly ButtonRow[];
  /** The photo or video that goes with the text. */
  media?: File | null;
  /** null sends now. */
  schedule?: Schedule | null;
  /** Buttons that keep working when the message is forwarded; only meaningful with buttons. */
  share?: boolean;
};

/** The text limit: a photo or video turns the text into a caption with the shorter limit. */
export function textLimit(data: Pick<GroupMessageData, "max_text" | "caption_max">, media: File | null): number {
  return media ? data.caption_max : data.max_text;
}

/** The send as the server's form: text, request token, the audience fields, the `btn_*` rows, the media and the schedule. */
export function buildSendForm({ text, token, audience, rows, media, schedule, share }: Composition, data: Pick<GroupMessageData, "segment_groups" | "notice_allowed">): FormData {
  const form = new FormData();
  form.append("text", text);
  form.append("request_token", token);
  audienceParams(audience, data).forEach((value, key) => form.append(key, value));
  appendButtonFields(form, rows);
  if (media) form.append("media", media);
  appendSchedule(form, schedule ?? null);
  appendShare(form, rows, share);
  return form;
}

/** `share_buttons` goes only with buttons: without any there is nothing to keep working. */
function appendShare(form: FormData, rows: readonly ButtonRow[], share: boolean | undefined): void {
  if (share && rows.length > 0) form.append("share_buttons", "1");
}

/** The test send: the message itself (text, buttons, media) with no audience, key or schedule. */
export function buildTestForm({ text, rows, media, share }: Pick<Composition, "text" | "rows" | "media" | "share">): FormData {
  const form = new FormData();
  form.append("text", text);
  appendButtonFields(form, rows);
  if (media) form.append("media", media);
  appendShare(form, rows, share);
  return form;
}
