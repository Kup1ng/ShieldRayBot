/** Persian number, money and date formatting plus the URL guards the screens rely on. */

import { faId, toLatinDigits, toPersianDigits } from "@/lib/digits";

let currency = "تومان";

export function setCurrency(value: string | null | undefined): void {
  currency = String(value || "تومان");
}

export function currencyLabel(): string {
  return currency;
}

/** A whole number with Persian digits and a Latin comma separator. */
export function num(value: unknown): string {
  return (Number(value) || 0).toLocaleString("fa-IR").replace(/٬/g, ",");
}

export function money(value: unknown): string {
  return `${num(value)} ${currency}`;
}

/** Persian/Arabic digits to ASCII, separators and spaces removed; null when not a whole number. */
export function parseAmount(value: unknown): number | null {
  const ascii = toLatinDigits(value).replace(/[,٬،\s]/g, "");
  return /^\d{1,12}$/.test(ascii) ? Number(ascii) : null;
}

/** Persian digits in labels the server builds with ASCII digits ("27.9 از 30 گیگ"). */
export function faDigits(value: unknown): string {
  return toPersianDigits(value);
}

export { faId };

function validDate(iso: unknown): Date | null {
  if (!iso) return null;
  const d = new Date(String(iso));
  return Number.isFinite(d.getTime()) ? d : null;
}

/** A date in the reader's Persian calendar, without the time. */
export function formatDate(iso: unknown): string {
  const d = validDate(iso);
  if (!d) return "";
  try {
    return new Intl.DateTimeFormat("fa-IR", { dateStyle: "medium" }).format(d);
  } catch {
    return d.toLocaleDateString("fa-IR");
  }
}

export function formatDateTime(iso: unknown): string {
  const d = validDate(iso);
  if (!d) return "";
  try {
    return new Intl.DateTimeFormat("fa-IR", { dateStyle: "medium", timeStyle: "short" }).format(d);
  } catch {
    return d.toLocaleString("fa-IR");
  }
}

const MINUTE_MS = 60 * 1000;
const RELATIVE_STEPS: Array<[number, number, Intl.RelativeTimeFormatUnit]> = [
  [60 * MINUTE_MS, MINUTE_MS, "minute"],
  [24 * 60 * MINUTE_MS, 60 * MINUTE_MS, "hour"],
  [7 * 24 * 60 * MINUTE_MS, 24 * 60 * MINUTE_MS, "day"],
];

/** «۲۵ شهریور» in the reader's current Persian year, the full date («۲۵ شهریور ۱۴۰۴») before it. */
function calendarDay(d: Date, now: number): string {
  try {
    const year = new Intl.DateTimeFormat("fa-IR", { year: "numeric" });
    if (year.format(d) !== year.format(new Date(now))) return formatDate(d.toISOString());
    return new Intl.DateTimeFormat("fa-IR", { day: "numeric", month: "long" }).format(d);
  } catch {
    return formatDate(d.toISOString());
  }
}

/** A moment with its time in a list row: «۲ آذر، ۰:۲۷» in the reader's current Persian year, «۲ آذر ۱۴۰۴، ۰:۲۷» before it. */
export function formatDayTime(iso: unknown, now: number = Date.now()): string {
  const d = validDate(iso);
  if (!d) return "";
  try {
    return `${calendarDay(d, now)}، ${new Intl.DateTimeFormat("fa-IR", { timeStyle: "short" }).format(d)}`;
  } catch {
    return formatDateTime(iso);
  }
}

/** A past moment as «۵ دقیقه پیش» / «دیروز»; a week or more back, its day («۲۵ شهریور», with the year only for another year). */
export function formatRelative(iso: unknown, now: number = Date.now()): string {
  const d = validDate(iso);
  if (!d) return "";
  const ago = now - d.getTime();
  if (ago < MINUTE_MS) return "همین حالا";
  const step = RELATIVE_STEPS.find(([limit]) => ago < limit);
  if (!step) return calendarDay(d, now);
  const amount = Math.floor(ago / step[1]);
  try {
    return new Intl.RelativeTimeFormat("fa", { numeric: "auto" }).format(-amount, step[2]);
  } catch {
    return formatDate(iso);
  }
}

/** Only absolute http(s) links may be opened; everything else becomes "". */
export function safeUrl(value: unknown): string {
  const s = String(value || "").trim();
  return /^https?:\/\/[^\s]+$/i.test(s) ? s : "";
}

/** Same-origin relative panel path, never protocol-relative or absolute. */
export function safePanelPath(path: unknown): string {
  const p = String(path || "");
  if (!p.startsWith("/") || p.startsWith("//") || p.includes("://") || p.includes("\\")) return "";
  return p;
}

const LOGO_PATH = /^\/media\/uploads\/[A-Za-z0-9_-]{1,96}\.(?:jpg|png)$/;

/** A shop's saved profile photo (.jpg) or brand logo (.png), the only logos the server serves, else "". */
export function safeLogoPath(value: unknown): string {
  const s = String(value || "");
  return LOGO_PATH.test(s) ? s : "";
}

export { copyText } from "@/lib/clipboard";
