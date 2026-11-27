/** The group-message form: its idempotency key and the fields one send posts. */

import { appendButtonFields } from "../../messageButtons/buttonRows";
import type { ButtonRow } from "../../messageButtons/types";
import { audienceParams } from "./audience";
import type { AudienceDraft, GroupMessageData } from "./types";

const REQUEST_KEY_BYTES = 16;

/** A fresh idempotency key (32 lowercase hex characters, the shape the server accepts). */
export function newRequestKey(): string {
  const bytes = new Uint8Array(REQUEST_KEY_BYTES);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export type Composition = { text: string; token: string; audience: AudienceDraft; rows: readonly ButtonRow[] };

/** The send as the server's form: text, request token, the audience fields, then the repeated `btn_*` rows. */
export function buildSendForm({ text, token, audience, rows }: Composition, data: Pick<GroupMessageData, "segment_groups" | "notice_allowed">): FormData {
  const form = new FormData();
  form.append("text", text);
  form.append("request_token", token);
  audienceParams(audience, data).forEach((value, key) => form.append(key, value));
  appendButtonFields(form, rows);
  return form;
}
