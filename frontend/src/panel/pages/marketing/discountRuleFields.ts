/** Form values of a discount rule or coupon program, the fields the handlers read, and the table's labels. */

import { fa, toman } from "../../core/format";
import type { CouponProgramRow, DiscountRuleRow, RuleChoice, RulePlanOption } from "./discountRulesTypes";

export const AUDIENCE_REPEAT = "repeat";
export const AUDIENCE_RETURNING = "returning";
export const AUDIENCE_EARLY_RENEWAL = "early_renewal";

/** The audiences that carry a day count: «بعد از ... روز بدون خرید» and «تا ... روز مانده به پایان». */
export const AUDIENCE_DAYS_LABELS: Record<string, string> = {
  [AUDIENCE_RETURNING]: "بعد از چند روز بدون خرید",
  [AUDIENCE_EARLY_RENEWAL]: "تا چند روز مانده به پایان سرویس",
};

export type RuleDraft = {
  name: string;
  audience: string;
  minPurchases: string;
  audienceDays: string;
  events: string[];
  planIds: string[];
  mode: "percent" | "fixed";
  percent: string;
  fixedAmount: string;
  maxPerOrder: string;
  minOrderAmount: string;
  customerMaxCount: string;
  maxUses: string;
  validDays: string;
  priority: string;
};

/** A new rule starts on every customer and every kind of purchase. */
export function emptyDraft(eventIds: string[]): RuleDraft {
  return {
    name: "",
    audience: "all",
    minPurchases: "1",
    audienceDays: "30",
    events: eventIds,
    planIds: [],
    mode: "percent",
    percent: "",
    fixedAmount: "",
    maxPerOrder: "",
    minOrderAmount: "0",
    customerMaxCount: "",
    maxUses: "",
    validDays: "",
    priority: "0",
  };
}

const textOf = (value: number | null): string => (value === null ? "" : String(value));

/** The end date counts from the moment of saving, so an edit starts from the days that are left. */
export function draftFromRule(rule: DiscountRuleRow): RuleDraft {
  return {
    name: rule.name,
    audience: rule.audience,
    minPurchases: rule.min_purchases > 0 ? String(rule.min_purchases) : "1",
    audienceDays: rule.audience_days > 0 ? String(rule.audience_days) : "30",
    events: [...rule.events],
    planIds: rule.plan_ids.map(String),
    mode: rule.mode,
    percent: rule.mode === "percent" ? rule.percent : "",
    fixedAmount: rule.mode === "fixed" ? String(rule.fixed_amount) : "",
    maxPerOrder: textOf(rule.max_per_order),
    minOrderAmount: String(rule.min_order_amount),
    customerMaxCount: textOf(rule.customer_max_count),
    maxUses: textOf(rule.max_uses),
    validDays: rule.remaining_days && rule.remaining_days > 0 ? String(rule.remaining_days) : "",
    priority: String(rule.priority),
  };
}

/** The message that stops a save before it is posted, or null. */
export function draftProblem(draft: RuleDraft): string | null {
  if (!draft.name.trim()) return "نام قانون را بنویسید.";
  if (!draft.events.length) return "حداقل یک نوع خرید را انتخاب کنید.";
  return null;
}

/** An empty optional field is left out, which the handler reads as «no limit». */
const optional = (value: string): string | undefined => value.trim() || undefined;

/** The form fields of the create and edit handlers. */
export function ruleFields(draft: RuleDraft): Record<string, string | string[] | undefined> {
  const percentMode = draft.mode === "percent";
  return {
    name: draft.name.trim(),
    audience: draft.audience,
    min_purchases: draft.audience === AUDIENCE_REPEAT ? draft.minPurchases : "0",
    audience_days: draft.audience in AUDIENCE_DAYS_LABELS ? draft.audienceDays : "0",
    event_new: draft.events.includes("new") ? "1" : undefined,
    event_renew: draft.events.includes("renew") ? "1" : undefined,
    event_addon: draft.events.includes("addon") ? "1" : undefined,
    plan_ids: draft.planIds,
    mode: draft.mode,
    percent: percentMode ? draft.percent : undefined,
    fixed_amount: percentMode ? undefined : draft.fixedAmount || "0",
    max_per_order: optional(draft.maxPerOrder),
    min_order_amount: draft.minOrderAmount || "0",
    customer_max_count: optional(draft.customerMaxCount),
    max_uses: optional(draft.maxUses),
    valid_days: optional(draft.validDays),
    priority: draft.priority || "0",
  };
}

export type ProgramDraft = {
  enabled: boolean;
  percent: string;
  maxDiscount: string;
  minPurchase: string;
  validDays: string;
  monthlyCap: string;
  inactiveDays: string;
};

export function programDraft(program: CouponProgramRow): ProgramDraft {
  return {
    enabled: program.enabled,
    percent: String(program.percent),
    maxDiscount: textOf(program.max_discount),
    minPurchase: String(program.min_purchase),
    validDays: String(program.valid_days),
    monthlyCap: textOf(program.monthly_cap),
    inactiveDays: String(program.inactive_days),
  };
}

/** The form fields of the coupon handler; each program sends only the extra field it has. */
export function programFields(program: CouponProgramRow, draft: ProgramDraft): Record<string, string | undefined> {
  return {
    enabled: draft.enabled ? "1" : undefined,
    percent: draft.percent,
    max_discount: optional(draft.maxDiscount),
    min_purchase: draft.minPurchase || "0",
    valid_days: draft.validDays,
    monthly_cap: program.has_monthly_cap ? optional(draft.monthlyCap) : undefined,
    inactive_days: program.has_inactive_days ? draft.inactiveDays : undefined,
  };
}

/** «۱۵٪» or «۲۰٬۰۰۰ تومان», with the per-order cap when there is one. */
export function reductionLabel(rule: Pick<DiscountRuleRow, "mode" | "percent" | "fixed_amount" | "max_per_order">): string {
  const base = rule.mode === "percent" ? `${fa(rule.percent)}٪` : toman(rule.fixed_amount);
  return rule.max_per_order ? `${base} · سقف ${toman(rule.max_per_order)}` : base;
}

/** The audience's own number: purchases before, days without a purchase, or days left on the service. */
export function audienceDetail(rule: Pick<DiscountRuleRow, "audience" | "min_purchases" | "audience_days">): string {
  if (rule.audience === AUDIENCE_REPEAT) return `حداقل ${fa(rule.min_purchases)} خرید قبلی`;
  if (rule.audience === AUDIENCE_RETURNING) return `بعد از ${fa(rule.audience_days)} روز بدون خرید`;
  if (rule.audience === AUDIENCE_EARLY_RENEWAL) return `تا ${fa(rule.audience_days)} روز مانده به پایان`;
  return "";
}

/** «۳ از ۱۰» with a limit, «۳» without one. */
export function usesLabel(rule: Pick<DiscountRuleRow, "used_count" | "max_uses">): string {
  return rule.max_uses === null ? fa(rule.used_count) : `${fa(rule.used_count)} از ${fa(rule.max_uses)}`;
}

/** «۵ سفارش · ۱۲۰٬۰۰۰ تومان تخفیف», or a dash when nothing was delivered. */
export function resultsLabel(results: DiscountRuleRow["results"]): string {
  return results.orders > 0 ? `${fa(results.orders)} سفارش · ${toman(results.discount)} تخفیف` : "—";
}

/** One muted line under the rule's name: purchase types, plans, minimum order and what is left of its time. */
export function ruleSummary(rule: DiscountRuleRow, events: RuleChoice[], plans: RulePlanOption[]): string {
  const eventLabels = events.filter((event) => rule.events.includes(event.id)).map((event) => event.label);
  const planNames = plans.filter((plan) => rule.plan_ids.includes(plan.id)).map((plan) => plan.label);
  const scope = rule.plan_ids.length ? (planNames.length === 1 ? planNames[0] : `${fa(rule.plan_ids.length)} پلن`) : "همهٔ پلن‌ها";
  const parts = [eventLabels.join("، "), scope];
  if (rule.min_order_amount > 0) parts.push(`حداقل خرید ${toman(rule.min_order_amount)}`);
  if (!rule.is_expired && rule.remaining_days !== null) parts.push(`${fa(rule.remaining_days)} روز تا پایان`);
  return parts.filter(Boolean).join(" · ");
}

/** The status the table shows: expired wins over on or off. */
export function ruleStatus(rule: Pick<DiscountRuleRow, "enabled" | "is_expired">): { label: string; color: "success" | "default" | "warning" } {
  if (rule.is_expired) return { label: "پایان‌یافته", color: "default" };
  return rule.enabled ? { label: "فعال", color: "success" } : { label: "متوقف", color: "warning" };
}
