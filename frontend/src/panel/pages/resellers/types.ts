/** Shapes of the reseller endpoints in app/api/panel_resellers_api.py. */

import type { Pager } from "../../ui/Data";
import type { HoldPanel, HoldRowFields } from "../accountHold/types";
import type { RiskTag } from "../users/types";

export type { RiskTag };

export type ShopStatus = "active" | "inactive";
export type SetupState = "complete" | "no_bot" | "none";

export type ResellerRow = HoldRowFields & {
  user_id: number;
  name: string;
  telegram_id: number;
  role: string;
  tag: RiskTag;
  status: ShopStatus;
  bot_username: string | null;
  web_username: string | null;
  setup: SetupState;
  /** For the warning before a full delete. */
  wallet_balance: number;
};

export type ResellerList = {
  /** Only the Owner may turn a shop off with all its services. */
  can?: { account_hold: boolean };
  q: string;
  color: string;
  color_tags: RiskTag[];
  rows: ResellerRow[];
  pager: Pager;
};

export type CreateOptions = {
  feature_perms: { key: string; label: string }[];
  color_tags: RiskTag[];
};

export type PanelSettings = {
  panel_url: string;
  custom_panel_url: string;
  default_panel_url: string;
  show_reseller_apply: boolean;
};

export type ColorTagData = { user_id: number; name: string; color_tag: string; tags: RiskTag[] };

export type ApplicationRow = {
  id: number;
  user_id: number | null;
  user_name: string;
  telegram_id: number | null;
  /** What the applicant wrote when applying; may be empty. */
  note: string;
  status: string;
  ops: ("approve" | "reject")[];
};

export type Applications = { rows: ApplicationRow[] };

export type EditProfile = {
  web_username: string | null;
  bot_username: string | null;
  bot_admin_ids: string;
  is_active: boolean;
};

export type ResellerEdit = {
  user: { id: number; name: string; telegram_id: number; role: string; wallet_balance: number; color_tag: string };
  profile: EditProfile;
  feature_perms: { key: string; label: string }[];
  selected_perms: string[];
  miniapp_status: string;
  color_tags: RiskTag[];
  topup_nonce: string;
  /** Always the platform scope; null when the staff member may not use it. */
  account_hold?: HoldPanel | null;
};

export type ShopReview = {
  rows: { service_id: number; customer_id: number; pg_username: string; attributed_shop: number | null; order_shops: (number | null)[] }[];
  shops: { id: number; label: string }[];
};
