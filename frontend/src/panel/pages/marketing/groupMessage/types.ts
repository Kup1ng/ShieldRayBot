/** /api/panel/broadcast and /api/panel/shop-broadcast (app/api/broadcast_pages.py): one composer for the owner and for a shop. */

import type { ButtonEditorData, PlanChoice } from "../../messageButtons/types";
import type { BroadcastRow } from "../types";

export type AudienceSegment = {
  key: string;
  label: string;
  hint: string;
  /** 0 when the segment has no day window, else the default number of days. */
  days: number;
  /** Plan and wallet filters narrow this segment. */
  filters: boolean;
};

export type SegmentGroup = { key: string; label: string; segments: AudienceSegment[] };

export type GroupMessageData = ButtonEditorData & {
  is_platform: boolean;
  page_path: string;
  segment_groups: SegmentGroup[];
  days_min: number;
  days_max: number;
  audience_plans: PlanChoice[];
  /** The owner may mark a message as a service notice that also reaches people who turned promotions off. */
  notice_allowed: boolean;
  /** A shop's cap of recipients per message. */
  recipient_limit: number | null;
  max_text: number;
  /** The campaigns page the staff member may open from here, or empty. */
  campaigns_href: string;
  history: BroadcastRow[];
  /** One per page load: a repeated submit of the same form queues one message. */
  request_token: string;
  button_plans: PlanChoice[];
};

/** The audience controls as the person set them (strings stay as typed; English digits). */
export type AudienceDraft = {
  group: string;
  segment: string;
  days: string;
  planId: string;
  minWallet: string;
  notice: boolean;
};

export type AudienceCountResult = { count: number; label: string };

export type CountState =
  | { status: "loading" }
  | { status: "ready"; count: number; label: string }
  | { status: "error"; message: string; retryable: boolean };
