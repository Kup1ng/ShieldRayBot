/** Shapes of /api/panel/discount-rules (app/api/discount_rule_pages.py). */

import type { MarketingSection } from "./types";

export type DiscountMode = "percent" | "fixed";

export type RuleResults = { orders: number; discount: number; sales: number };

export type DiscountRuleRow = {
  id: number;
  name: string;
  enabled: boolean;
  audience: string;
  min_purchases: number;
  audience_days: number;
  events: string[];
  plan_ids: number[];
  mode: DiscountMode;
  /** Decimal text such as "12.5". */
  percent: string;
  fixed_amount: number;
  max_per_order: number | null;
  min_order_amount: number;
  customer_max_count: number | null;
  max_uses: number | null;
  used_count: number;
  remaining_days: number | null;
  is_expired: boolean;
  priority: number;
  results: RuleResults;
};

export type RulePlanOption = { id: number; label: string; is_active: boolean };

export type RuleChoice = { id: string; label: string };

export type CouponTrigger = "next_purchase" | "referral_welcome" | "referral_reward" | "win_back";

export type CouponProgramRow = {
  trigger: CouponTrigger;
  label: string;
  enabled: boolean;
  has_monthly_cap: boolean;
  has_inactive_days: boolean;
  percent: number;
  max_discount: number | null;
  min_purchase: number;
  valid_days: number;
  monthly_cap: number | null;
  inactive_days: number;
  results: { issued: number; used: number };
};

export type DiscountRulesData = {
  sections: MarketingSection[];
  rules: DiscountRuleRow[];
  plans: RulePlanOption[];
  audiences: RuleChoice[];
  events: RuleChoice[];
  max_percent: number;
  programs: CouponProgramRow[];
  max_coupon_percent: number;
  max_coupon_days: number;
  budget: { monthly: number; used: number };
  report_days: number;
};
