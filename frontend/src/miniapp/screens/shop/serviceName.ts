/**
 * The service name a buyer may give a new service. The rules are the server's
 * (app/services/custom_service_name.py): 3 to 16 English letters or digits, no space; a name already
 * in use is refused by the server when the order is paid for.
 */
import { toLatinDigits } from "@/lib/digits";

import { faDigits } from "../../core/format";

export const NAME_MIN = 3;
export const NAME_MAX = 16;
/** The server refuses anything longer than this before reading it (miniapp_buy_extras). */
export const NAME_INPUT_MAX = 64;
export const NAME_REQUIRED = "نام سرویس را وارد کنید.";
export const NAME_HAS_SPACE = "استفاده از فاصله در نام سرویس مجاز نیست.";
export const NAME_BAD_CHARS = "نام سرویس فقط حروف و اعداد انگلیسی می‌پذیرد.";
export const NAME_TOO_LONG = `نام سرویس حداکثر ${faDigits(NAME_MAX)} کاراکتر است.`;
export const NAME_TOO_SHORT = `نام سرویس دست‌کم ${faDigits(NAME_MIN)} کاراکتر است.`;
/** The rules listed under the field, as the Owner worded them. */
export const NAME_RULE_LINES = [
  `حداکثر ${faDigits(NAME_MAX)} کاراکتر شامل حروف و اعداد انگلیسی`,
  "استفاده از فاصله مجاز نیست",
  "نام کاربری تکراری مجاز نیست",
];

const LETTERS = "abcdefghijklmnopqrstuvwxyz";
const LETTERS_AND_DIGITS = `${LETTERS}0123456789`;
const RANDOM_LENGTH = 8;

/** The name as the server reads it: trimmed, Persian digits as English ones, without a leading «@», lower-cased. */
export function cleanServiceName(raw: string): string {
  return toLatinDigits(raw.trim()).replace(/^@+/, "").toLowerCase();
}

/** Why `raw` cannot be sent, or null when it is a valid name (the server checks the same, in the same order). */
export function serviceNameProblem(raw: string): string | null {
  const name = cleanServiceName(raw);
  if (!name) return NAME_REQUIRED;
  if (/\s/.test(name)) return NAME_HAS_SPACE;
  if (!/^[a-z0-9]+$/.test(name)) return NAME_BAD_CHARS;
  if (name.length > NAME_MAX) return NAME_TOO_LONG;
  if (name.length < NAME_MIN) return NAME_TOO_SHORT;
  return null;
}

/** «تصادفی»: a letter, then seven letters or digits (`random` returns [0, 1)). */
export function randomServiceName(random: () => number = secureRandom): string {
  const pick = (chars: string) => chars[Math.floor(random() * chars.length) % chars.length];
  let name = pick(LETTERS);
  for (let i = 1; i < RANDOM_LENGTH; i += 1) name += pick(LETTERS_AND_DIGITS);
  return name;
}

function secureRandom(): number {
  const buffer = new Uint32Array(1);
  globalThis.crypto.getRandomValues(buffer);
  return buffer[0] / 2 ** 32;
}
