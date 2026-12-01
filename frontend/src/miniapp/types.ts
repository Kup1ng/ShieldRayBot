/** Shapes returned by /api/mini/*. Fields the screens do not read stay out on purpose. */

export type Persona = "admin" | "reseller" | "user";

export type ViewId =
  | "home"
  | "services"
  | "service"
  | "shop"
  | "account"
  | "support"
  | "ticket"
  | "club"
  | "review"
  | "ops";

export type NavItem = { id: ViewId; label: string; icon?: string };

export type Brand = {
  name?: string;
  accent?: string;
  logo_url?: string;
  /** Only when the shop (or platform) saved a dark-theme brand logo. */
  logo_url_dark?: string;
  notice?: string;
  [key: string]: unknown;
};

export type HomeSummary = {
  service_count: number;
};

export type CustomerSummary = {
  wallet: number;
  wallet_pay_enabled: boolean;
  qr_enabled: boolean;
  commerce_allowed: boolean;
  home: HomeSummary;
  badges?: { support?: number; club?: number; [key: string]: number | undefined };
  invite_code?: string;
  /** Present (true) only where the shop or platform runs a loyalty club; `points` is the customer's balance there. */
  loyalty_enabled?: boolean;
  points?: number;
  /** Extras of the purchase flow: a required service name, free checkout for shop staff, and whether the
   * shop takes discount codes (its «کد تخفیف» switch; missing means yes). */
  checkout?: { service_name_required?: boolean; staff_free?: boolean; discount_code_enabled?: boolean };
  /** What «پشتیبانی» does: the ticket screen, or (link mode) a chat with the shop's support account. */
  support_mode?: "ticket" | "link";
  support_url?: string;
  [key: string]: unknown;
};

export type MePayload = {
  persona: Persona;
  nav: NavItem[];
  /** Only in a shop's Mini App: the sections that shop has opened. */
  sections?: string[];
  shop?: { name?: string };
  user: { id: number; name: string; role: string; wallet: number };
  currency: string;
  panel_base: string;
  commerce_allowed: boolean;
  brand: Brand;
  customer: CustomerSummary;
};

export type Route = {
  view: ViewId;
  serviceId?: number | null;
  ticketId?: number | null;
  /** A follow-up to run on arrival, e.g. "renew" on a service screen. */
  then?: string | null;
};

export type ResourceName = "plans" | "activity" | "ops" | "topup" | "support" | "guides" | "club" | "review";

export type Resource<T = unknown> =
  | { status: "loading" }
  | { status: "ready"; data: T }
  | { status: "error"; error: string };
