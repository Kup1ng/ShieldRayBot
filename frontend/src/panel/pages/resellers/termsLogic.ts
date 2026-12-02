/** Validation and wording of the discount model's screens; the server re-checks every value. */

import { digitsOnly, fa, toman } from "../../core/format";
import type { ChargeKind, DiscountMode, PlanScope, Standing, TermsBody } from "./termsTypes";

export const MAX_PERCENT = 100;
export const MAX_LEVEL_TITLE = 64;
export const MAX_LEVEL_AMOUNT = 10 ** 12;
/** The largest sale price the server accepts (app/services/catalog_pricing.py MAX_PRICE). */
export const MAX_SALE_PRICE = 2_000_000_000;

export const MODE_LABELS: Record<DiscountMode, string> = { level: "بر اساس سطح ماهانه", fixed: "درصد ثابت" };
export const SCOPE_LABELS: Record<PlanScope, string> = { all: "همهٔ پلن‌ها", selected: "پلن‌های انتخاب‌شده" };
export const CHARGE_KIND_LABELS: Record<ChargeKind, string> = { new: "خرید", renew: "تمدید", addon: "بستهٔ افزودنی" };

/** A whole number from what was typed (Persian digits and grouping accepted), or null when there is none. */
export function wholeNumber(raw: string): number | null {
  const digits = digitsOnly(raw);
  if (!digits) return null;
  const value = Number(digits);
  return Number.isSafeInteger(value) ? value : null;
}

/** Why a typed percent is not accepted, or null when it is a whole number from 0 to 100. */
export function percentError(raw: string): string | null {
  const value = wholeNumber(raw);
  return value === null || value > MAX_PERCENT ? "درصد تخفیف باید بین ۰ تا ۱۰۰ باشد" : null;
}

export function percentFrom(raw: string): number {
  return Math.min(MAX_PERCENT, wholeNumber(raw) ?? 0);
}

/** Plan ids from the checkbox values: sorted, without repeats, and without anything that is not an id. */
export function planIdsFrom(values: readonly string[]): number[] {
  const ids = values.map(Number).filter((id) => Number.isSafeInteger(id) && id > 0);
  return [...new Set(ids)].sort((a, b) => a - b);
}

export type TermsDraft = { mode: DiscountMode; percent: string; scope: PlanScope; selected: number[] };

/** Why the draft cannot be saved yet, or null. Only the fixed mode needs a percent. */
export function termsError(draft: TermsDraft): string | null {
  if (draft.mode === "fixed") {
    const problem = percentError(draft.percent);
    if (problem) return problem;
  }
  if (draft.scope === "selected" && draft.selected.length === 0) return "حداقل یک پلن را انتخاب کنید یا «همهٔ پلن‌ها» را بزنید";
  return null;
}

export function termsBody(draft: TermsDraft): TermsBody {
  return {
    discount_mode: draft.mode,
    discount_percent: draft.mode === "fixed" ? percentFrom(draft.percent) : 0,
    plan_scope: draft.scope,
    selected_plan_ids: draft.scope === "selected" ? draft.selected : [],
  };
}

/** How much more the shop must buy this month to reach the next level, or null (fixed mode, or the top level). */
export function remainingToNext(standing: Standing): number | null {
  if (standing.mode !== "level" || standing.next_level_min === null) return null;
  return Math.max(0, standing.next_level_min - standing.monthly_total);
}

/** Who reads the standing: the shop itself, or the Owner looking at one shop. */
export type StandingAudience = "shop" | "owner";

/** The standing in one sentence: the current percent, and what the next level asks. */
export function standingSentence(standing: Standing, audience: StandingAudience = "shop"): string {
  if (standing.mode === "fixed") return `تخفیف ثابت ${fa(standing.percent)}٪ است و با خرید ماهانه تغییر نمی‌کند.`;
  const remaining = remainingToNext(standing);
  const owner = audience === "owner";
  const noLevel = owner ? "این نماینده هنوز به هیچ سطحی نرسیده است" : "هنوز به هیچ سطحی نرسیده‌اید";
  const level = standing.level_title ? `سطح «${standing.level_title}»` : noLevel;
  if (remaining === null) return `${level}؛ ${fa(standing.percent)}٪ تخفیف. بالاترین سطح حاصل شده است.`;
  const reaches = owner ? "می‌رسد" : "می‌رسید";
  return `${level}؛ ${fa(standing.percent)}٪ تخفیف. با ${toman(remaining)} خرید دیگر به ${fa(standing.next_level_percent ?? 0)}٪ ${reaches}.`;
}

export type LevelDraft = { title: string; minimum: string; percent: string };

/** Why a level cannot be saved, or null. */
export function levelError(draft: LevelDraft): string | null {
  const title = draft.title.trim();
  if (!title || title.length > MAX_LEVEL_TITLE) return `عنوان سطح باید بین ۱ تا ${fa(MAX_LEVEL_TITLE)} نویسه باشد`;
  const minimum = wholeNumber(draft.minimum);
  if (minimum === null || minimum > MAX_LEVEL_AMOUNT) return "حداقل خرید ماهانه را به تومان و عددی صحیح وارد کنید";
  return percentError(draft.percent);
}

export type SaleDraft = { value: number | null; error: string | null };

/** A typed sale price: a positive whole number up to the server's limit. */
export function parseSalePrice(raw: string): SaleDraft {
  const value = wholeNumber(raw);
  if (value === null || value < 1 || value > MAX_SALE_PRICE) {
    return { value: null, error: `قیمت فروش باید عددی صحیح از ۱ تا ${toman(MAX_SALE_PRICE)} باشد` };
  }
  return { value, error: null };
}

/** What the shop earns on one sale: the sale price minus what it pays the Owner. Negative means a loss. */
export function margin(salePrice: number, cost: number): number {
  return salePrice - cost;
}

export function isBelowCost(salePrice: number, cost: number): boolean {
  return salePrice < cost;
}

const JALALI_MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"];
const MONTH_KEY = /^(\d{4})-(\d{2})$/;

/** «آبان ۱۴۰۵» for the server's month key «1405-08»; an unknown shape shows as «این ماه». */
export function monthLabel(key: string): string {
  const match = MONTH_KEY.exec(key);
  const name = match ? JALALI_MONTHS[Number(match[2]) - 1] : undefined;
  return match && name ? `${name} ${fa(Number(match[1]))}`.replace("٬", "") : "این ماه";
}
