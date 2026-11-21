/**
 * The notice the server puts into the status page (app/api/notice_page.py): an error, the setup
 * gate or the result of a payment. It arrives as JSON in `<meta name="pg-notice">`; every value is
 * data, so text is shown as text and links are checked before they are used.
 */

import type { TileTone } from "@/components/ui/IconTile";

export const NOTICE_META_NAME = "pg-notice";
const MAX_TEXT = 2000;
const MAX_ITEMS = 12;
/** How long the https address waits before it replaces a `tg://` link Telegram did not take over. */
export const TELEGRAM_FALLBACK_MS = 900;

export type NoticeLink = { href: string; label: string; fallback_href: string };
export type NoticeStep = { title: string; body: string; code: string };
export type NoticeGuide = { heading: string; steps: NoticeStep[]; note: string };
export type NoticeForm = { action: string; fields: Array<{ name: string; value: string }>; submit_label: string };

export type Notice = {
  /** An HTTP code ("404") or ok / warn / pending / error. */
  tone: string;
  title: string;
  message: string;
  details: string[];
  ref: string;
  guide: NoticeGuide | null;
  primary: NoticeLink | null;
  secondary: NoticeLink | null;
  form: NoticeForm | null;
  footer: string;
  brand: string;
  version: string;
  document_title: string;
};

function text(value: unknown): string {
  return typeof value === "string" ? value.slice(0, MAX_TEXT) : "";
}

function record(value: unknown): Record<string, unknown> | null {
  return value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
}

function list(value: unknown): unknown[] {
  return Array.isArray(value) ? value.slice(0, MAX_ITEMS) : [];
}

function parseLink(value: unknown): NoticeLink | null {
  const raw = record(value);
  if (!raw) return null;
  const href = linkHref(text(raw.href));
  return href ? { href, label: text(raw.label), fallback_href: linkHref(text(raw.fallback_href)) } : null;
}

function parseGuide(value: unknown): NoticeGuide | null {
  const raw = record(value);
  if (!raw) return null;
  const steps = list(raw.steps).flatMap((item) => {
    const step = record(item);
    return step ? [{ title: text(step.title), body: text(step.body), code: text(step.code) }] : [];
  });
  const guide = { heading: text(raw.heading), steps, note: text(raw.note) };
  return guide.heading || guide.steps.length || guide.note ? guide : null;
}

function parseForm(value: unknown): NoticeForm | null {
  const raw = record(value);
  const action = raw ? sitePath(text(raw.action)) : "";
  if (!raw || !action) return null;
  const fields = list(raw.fields).flatMap((item) => {
    const field = record(item);
    return field && text(field.name) ? [{ name: text(field.name), value: text(field.value) }] : [];
  });
  return { action, fields, submit_label: text(raw.submit_label) };
}

/** The notice in `raw`, or null when it is not one (a missing or damaged tag). */
export function parseNotice(raw: unknown): Notice | null {
  const data = record(raw);
  if (!data || !text(data.title)) return null;
  return {
    tone: text(data.tone) || "error",
    title: text(data.title),
    message: text(data.message),
    details: list(data.details).map(text).filter(Boolean),
    ref: text(data.ref),
    guide: parseGuide(data.guide),
    primary: parseLink(data.primary),
    secondary: parseLink(data.secondary),
    form: parseForm(data.form),
    footer: text(data.footer),
    brand: text(data.brand),
    version: text(data.version),
    document_title: text(data.document_title),
  };
}

/** The notice carried by the page's `<meta>` tag, or null. */
export function readNotice(doc: Document = document): Notice | null {
  const content = doc.querySelector(`meta[name="${NOTICE_META_NAME}"]`)?.getAttribute("content");
  if (!content) return null;
  try {
    return parseNotice(JSON.parse(content));
  } catch {
    return null;
  }
}

const CONTROL_OR_BACKSLASH = /[\u0000-\u001f\u007f\\]/;

/** A path on this site; "" for anything else (another host, a protocol-relative address, control characters). */
export function sitePath(raw: string): string {
  return raw.startsWith("/") && !raw.startsWith("//") && !CONTROL_OR_BACKSLASH.test(raw) ? raw : "";
}

/** A link target the page may use: a site path, the Telegram app link or an https address; "" otherwise. */
export function linkHref(raw: string): string {
  if (!raw || CONTROL_OR_BACKSLASH.test(raw)) return "";
  if (raw.startsWith("/")) return sitePath(raw);
  return /^(tg:\/\/|https:\/\/)/i.test(raw) ? raw : "";
}

/** Text with `code` spans written between backticks, as the server sends commands and paths. */
export function codeSegments(value: string): Array<{ text: string; code: boolean }> {
  return value
    .split("`")
    .map((part, index) => ({ text: part, code: index % 2 === 1 }))
    .filter((part) => part.text);
}

export type ToneStyle = { icon: string; tile: TileTone };

const TONES: Record<string, ToneStyle> = {
  ok: { icon: "solar:check-circle-bold", tile: "green" },
  "200": { icon: "solar:check-circle-bold", tile: "green" },
  warn: { icon: "solar:danger-circle-bold", tile: "yellow" },
  pending: { icon: "solar:clock-circle-bold", tile: "yellow" },
  error: { icon: "solar:close-circle-bold", tile: "red" },
  "403": { icon: "solar:lock-keyhole-bold", tile: "yellow" },
  "404": { icon: "solar:magnifer-bold", tile: "blue" },
  "500": { icon: "solar:danger-triangle-bold", tile: "red" },
};
const DEFAULT_TONE: ToneStyle = { icon: "solar:info-circle-bold", tile: "purple" };

export function toneStyle(tone: string): ToneStyle {
  return TONES[tone] ?? DEFAULT_TONE;
}

/** «HTTP 404» for an HTTP code; named tones carry no label. */
export function kickerOf(tone: string): string {
  return /^\d{3}$/.test(tone) ? `HTTP ${tone}` : "";
}

type TelegramWindow = { Telegram?: { WebApp?: { openTelegramLink?: (url: string) => void } } };

/**
 * Open a link of the page. Inside Telegram the https `t.me` address goes through its own handler; a
 * `tg://` link hands over to the app and falls back to https when the page stays visible.
 */
export function openLink(link: Pick<NoticeLink, "href" | "fallback_href">, win: Window & TelegramWindow = window): void {
  const app = win.Telegram?.WebApp;
  if (typeof app?.openTelegramLink === "function" && link.fallback_href.startsWith("https://t.me/")) {
    app.openTelegramLink(link.fallback_href);
    return;
  }
  win.location.assign(link.href);
  if (link.href.startsWith("tg:") && link.fallback_href) {
    win.setTimeout(() => {
      if (!win.document.hidden) win.location.assign(link.fallback_href);
    }, TELEGRAM_FALLBACK_MS);
  }
}
