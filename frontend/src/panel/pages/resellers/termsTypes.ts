/** Shapes of the discount-model endpoints (app/api/reseller_terms_api.py, app/services/reseller_terms.py). */

export type DiscountMode = "level" | "fixed";
export type PlanScope = "all" | "selected";

/** Where a shop stands this Jalali month: the percent it pays now and what is left to the next level. */
export type Standing = {
  mode: DiscountMode;
  percent: number;
  month_key: string;
  monthly_total: number;
  level_id: number | null;
  level_title: string | null;
  next_level_min: number | null;
  next_level_percent: number | null;
};

export type TermsPlan = { id: number; name: string; price: number; is_trial: boolean; selected: boolean };

export type ShopTerms = {
  reseller_id: number;
  discount_mode: DiscountMode;
  discount_percent: number;
  plan_scope: PlanScope;
  selected_plan_ids: number[];
  plans: TermsPlan[];
  standing: Standing;
};

export type TermsBody = {
  discount_mode: DiscountMode;
  discount_percent: number;
  plan_scope: PlanScope;
  selected_plan_ids: number[];
};

export type DiscountLevel = { id: number; title: string; min_monthly_amount: number; discount_percent: number };
export type LevelsAnswer = { levels: DiscountLevel[] };
export type LevelBody = { title: string; min_monthly_amount: number; discount_percent: number };

export type ChargeKind = "new" | "renew" | "addon";

export type ReviewCharge = {
  id: number;
  order_id: number | null;
  reseller_id: number;
  reseller_name: string;
  kind: ChargeKind;
  status: string;
  list_amount: number;
  percent: number;
  charged_amount: number;
  created_at: string | null;
};
export type ChargesAnswer = { charges: ReviewCharge[] };

export type MyPriceRow = {
  plan_id: number;
  name: string;
  duration_days: number;
  data_limit_gb: number | null;
  owner_price: number;
  my_cost: number;
  sale_price: number;
  is_custom_price: boolean;
};

export type MyPrices = { plans: MyPriceRow[]; standing: Standing; wallet_balance: number };
