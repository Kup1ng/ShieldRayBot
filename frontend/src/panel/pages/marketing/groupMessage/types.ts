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
  /** The text limit once a photo or video is attached. */
  caption_max: number;
  /** Today and the next seven days in Tehran, for «زمان ارسال». */
  send_days: SendDay[];
  /** The campaigns page the staff member may open from here, or empty. */
  campaigns_href: string;
  /** The channels page the staff member may open from here, or empty. */
  channels_href?: string;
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

export type SendDay = { offset: number; label: string };

/** One group of failures with the same cause, most common first. */
export type FailureReason = { kind: string; label: string; hint: string; count: number };

/** What a retry would cover; `existing_id` is a resend already queued. */
export type RetryOffer = { failed: number; with_unknown: number; existing_id: number | null };

/** GET {page_path}/history/{id}: the history row plus why people failed and what a resend offers. */
export type BroadcastDetail = BroadcastRow & {
  reasons: FailureReason[];
  /** Failures from before reasons were recorded. */
  unrecorded: number;
  unknown_hint: string;
  /** null while the send is still running. */
  retry: RetryOffer | null;
};
