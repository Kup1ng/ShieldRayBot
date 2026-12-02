/** Number, date and status formatting shared by every panel page (Persian digits, bidi-safe). */

import { digitsOnly, faId, toLatinDigits, toPersianDigits } from "@/lib/digits";

export type ChipColor = "default" | "accent" | "success" | "warning" | "danger";

const FA = "fa-IR";

const SCALES: [number, string][] = [
  [1e9, "میلیارد"],
  [1e6, "میلیون"],
  [1e3, "هزار"],
];

/** Whole numbers with Persian digits and grouping; a missing value shows a dash. */
export function fa(value: number | string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = Number(value);
  return Number.isFinite(n) ? n.toLocaleString(FA) : String(value);
}

/** An amount in the shop currency (toman), grouped: «۱۵۰٬۰۰۰ تومان». */
export function toman(value: number | string | null | undefined): string {
  const text = fa(value);
  return text === "—" ? text : `${text} تومان`;
}

/** Short axis or tile label: «۴٫۸ میلیون», «۲۵۰ هزار», «۹۰۰». */
export function compactToman(value: number): string {
  const n = Math.abs(Number(value) || 0);
  for (const [size, word] of SCALES) {
    if (n >= size) return `${(Math.round((n / size) * 100) / 100).toLocaleString(FA)} ${word}`;
  }
  return fa(Math.round(n));
}

/** A server timestamp as a short Jalali date and time; an unreadable value shows a dash. */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(FA, { dateStyle: "short", timeStyle: "short" }).format(date);
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(FA, { dateStyle: "medium" }).format(date);
}

/** Digits of a text the server built («۲۷٫۹ از ۳۰ گیگ», a Tehran date): Persian on screen. */
export function faText(value: string | number | null | undefined): string {
  return toPersianDigits(value);
}

export { digitsOnly, faId };

const NUMERIC = /^-?\d+(\.\d+)?$/;

/** A plain decimal, typed in any digit script. */
export function isNumeric(raw: string): boolean {
  return NUMERIC.test(toLatinDigits(raw).trim());
}
