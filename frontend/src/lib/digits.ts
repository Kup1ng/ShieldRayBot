/**
 * Digit scripts. The code, the state and the server always hold English digits; the screen shows
 * numbers in Persian digits. Typing accepts Persian, Arabic-Indic and English digits alike.
 */

const PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹";
const ARABIC_INDIC_DIGITS = "٠١٢٣٤٥٦٧٨٩";
const PERSIAN_DECIMAL = "٫";
const MINUS_SIGNS = /[−–—]/g;
const GROUPING_MARKS = /[,٬،\s ]/g;

/** Persian and Arabic-Indic digits to English ones; every other character stays as it is. */
export function toLatinDigits(value: unknown): string {
  return String(value ?? "")
    .replace(/[۰-۹]/g, (digit) => String(PERSIAN_DIGITS.indexOf(digit)))
    .replace(/[٠-٩]/g, (digit) => String(ARABIC_INDIC_DIGITS.indexOf(digit)));
}

/** English digits to Persian ones, and the point between two digits to «٫»; other text stays as it is. */
export function toPersianDigits(value: unknown): string {
  return String(value ?? "")
    .replace(/[0-9]/g, (digit) => PERSIAN_DIGITS[Number(digit)])
    .replace(/([۰-۹])\.(?=[۰-۹])/g, `$1${PERSIAN_DECIMAL}`);
}

export type NumberTextOptions = {
  /** A decimal point is kept (once). */
  decimal?: boolean;
  /** A leading minus sign is kept. */
  negative?: boolean;
  /** Separators between values become one space instead of being dropped (a list of ids). */
  keepSpaces?: boolean;
};

/**
 * What a person typed or pasted into a numeric field, as English-digit text: grouping marks are dropped,
 * «٫» becomes the point, and anything that is not part of the number is removed.
 */
export function normalizeNumberText(raw: unknown, { decimal = false, negative = false, keepSpaces = false }: NumberTextOptions = {}): string {
  const latin = toLatinDigits(raw)
    .replace(MINUS_SIGNS, "-")
    .replace(GROUPING_MARKS, keepSpaces ? " " : "")
    .replace(new RegExp(PERSIAN_DECIMAL, "g"), ".");
  const isNegative = negative && latin.trimStart().startsWith("-");
  const body = latin.replace(decimal ? /[^0-9. ]/g : /[^0-9 ]/g, "").replace(/ {2,}/g, " ");
  const dot = body.indexOf(".");
  const single = dot < 0 ? body : `${body.slice(0, dot + 1)}${body.slice(dot + 1).replace(/\./g, "")}`;
  return `${isNegative ? "-" : ""}${single}`;
}

/** English digits only, everything else dropped: a pasted «۱۵۰٬۰۰۰» becomes "150000". */
export function digitsOnly(raw: unknown): string {
  return normalizeNumberText(raw);
}

/** A numeric id for display: Persian digits, never grouped. */
export function faId(value: number | string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return toPersianDigits(String(value));
}
