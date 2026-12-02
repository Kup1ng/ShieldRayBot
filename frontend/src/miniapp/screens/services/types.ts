/** Shapes of the /api/mini/service* responses used by the services screens. */

export type ServiceRow = {
  id: number;
  username?: string;
  plan_id?: number | null;
  status?: string;
  status_fa?: string;
  is_cancelled?: boolean;
  cancellation_pending?: boolean;
  subscription_url?: string;
  traffic?: string;
  traffic_pct?: number | null;
  traffic_left?: string;
  expire?: string;
  expire_at?: string | null;
  expire_days?: number | null;
  expire_days_label?: string;
  pending_start?: boolean;
  error?: string | null;
  error_message?: string | null;
  auto_renew?: AutoRenewState;
  /** The shop lets this customer change this service's subscription link (single-service response). */
  link_reset_allowed?: boolean;
  /** What was bought (only on the single-service response); null for a service without a plan. */
  plan?: PurchasedPlan | null;
};

/** `category` is the «نوع سرویس»; `days`/`gb` null mean unlimited. */
export type PurchasedPlan = { name: string; category: string | null; days: number | null; gb: number | null };

/** The service page's «تمدید خودکار» switch; `blocked` while an earlier purchase waits for support. */
export type AutoRenewState = { enabled: boolean; blocked: boolean };

/** `?all=1`: every service's name and cached status; `truncated` when the server stopped at its limit. */
export type ServicesPayload = { items: ServiceRow[]; truncated?: boolean; import_enabled?: boolean };

/** A displayed price: the current one, and the earlier one while a discount runs. */
export type Quote = {
  price: number;
  original_price?: number | null;
  discount_ends_at?: string | null;
};

export type PlanItem = Quote & {
  id: number;
  name: string;
  days?: number | null;
  gb?: number | null;
  is_trial?: boolean;
};

/** The frozen terms of the chosen plan: null volume is unlimited, 0 seconds is unlimited time. */
export type RenewTerms = { volume_bytes?: number | null; duration_seconds?: number; carry_remaining?: boolean };

export type RenewPreview = Quote & {
  plan_name: string;
  terms: RenewTerms;
  request_key: string;
  /** The server's own text of the result (written for the bot); the figures below say the same. */
  lines?: string[];
  warnings?: string[];
  /** The server's text of the loss warning (also in `warnings`); the Mini App writes its own from the figures. */
  carry_warning?: string | null;
  notice?: string;
  /** null = unlimited. */
  remaining_bytes?: number | null;
  result_remaining_bytes?: number | null;
  remaining_seconds?: number | null;
  result_seconds?: number | null;
  /** Unix seconds of the new expiry; null when there is none (unlimited time, or waiting for the first connection). */
  result_expire?: number | null;
  pending_start?: boolean;
  /** Both parts carry (older servers send only this). */
  carry_remaining?: boolean;
  /** Each part on its own: the remaining volume, the remaining time. */
  carry_volume?: boolean;
  carry_time?: boolean;
};

export type AutomationChoice = Quote & { id: number; name: string };

export type AutomationAction = {
  action: string;
  label: string;
  enabled: boolean;
  choice_id: number | null;
  unavailable?: boolean;
  choices: AutomationChoice[];
};

export type AutomationData = {
  needs_review?: boolean;
  pending_order_id?: number | null;
  actions: AutomationAction[];
};

export type CancellationRow = {
  status: string;
  label: string;
  refund_amount?: number | null;
  operator_note?: string | null;
};

/** What the shop's cancellation policy offers for this service right now. */
export type CancellationOffer = {
  can_request: boolean;
  blocked_reason: string | null;
  /** The refund is credited at once without an operator. */
  auto: boolean;
  refund: "remaining" | "full" | "none" | string;
  fee_percent: number;
  /** Null when the panel did not answer or the shop gives nothing back. */
  quote: { amount: number; paid_amount: number; remaining_percent: number } | null;
};

/** A photo step or a video the browser can show: `url` is a same-origin link the server signed. */
export type GuideMedia = { id: string; kind: "photo" | "video"; url: string; caption: string };

export type Guide = {
  id: string;
  title: string;
  body: string;
  links: Array<{ label: string; url: string }>;
  opens_subscription: boolean;
  media_count: number;
  /** Steps first, then videos; only web uploads (media a bot holds are only sent to the chat). */
  media?: GuideMedia[];
  /** Photos and videos that exist only in a bot's chat. */
  bot_only_count?: number;
};

export const UNKNOWN_OUTCOME = "نتیجهٔ درخواست مشخص نشد. پیش از تلاش دوباره، سرویس‌ها و تراکنش‌ها را بررسی کنید.";
export const RENEW_UNKNOWN_OUTCOME = "نتیجهٔ تمدید مشخص نشد. دوباره «پرداخت» را بزنید؛ این تمدید فقط یک بار انجام می‌شود.";

/** GET /api/mini/service/{id}/link-reset: whether the shop offers a new link and how many changes remain. */
export type LinkResetOffer = { offered: boolean; left: number };

/** POST /api/mini/service/{id}/link-reset: `subscription_url` only when the change is done. */
export type LinkResetOutcome = { status: string; subscription_url: string | null };
