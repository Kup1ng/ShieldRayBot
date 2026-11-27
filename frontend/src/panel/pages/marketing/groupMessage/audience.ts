/** Audience picker rules: which controls a segment shows, and the query and form fields they produce. */

import type { AudienceDraft, AudienceSegment, GroupMessageData, SegmentGroup } from "./types";

/** Debounce before the live count asks the server, so typing a number sends one request. */
export const COUNT_DEBOUNCE_MS = 400;

/** Segment keys the server may add are drawn with the generic icon until they get their own. */
const FALLBACK_ICON = "solar:users-group-two-rounded-linear";
export const SEGMENT_ICONS: Record<string, string> = {
  all: "solar:users-group-rounded-bold",
  users: "solar:user-bold",
  active: "solar:shield-check-bold",
  expiring: "solar:hourglass-bold",
  expired: "solar:clock-circle-bold",
  no_service: "solar:user-cross-bold",
  buyers: "solar:cart-large-2-bold",
  loyal: "solar:medal-ribbon-bold",
  never_bought: "solar:forbidden-circle-linear",
  trial: "solar:test-tube-bold",
  inactive: "solar:history-bold",
  new: "solar:user-plus-bold",
  resellers: "solar:shop-bold",
  admins: "solar:shield-keyhole-bold",
};

export function segmentIcon(key: string): string {
  return SEGMENT_ICONS[key] ?? FALLBACK_ICON;
}

export function findSegment(groups: readonly SegmentGroup[], key: string): AudienceSegment | null {
  for (const group of groups) {
    const found = group.segments.find((segment) => segment.key === key);
    if (found) return found;
  }
  return null;
}

function dayText(segment: AudienceSegment | null): string {
  return segment && segment.days > 0 ? String(segment.days) : "";
}

/** The first segment of the first group, with its default day window. */
export function initialAudience(groups: readonly SegmentGroup[]): AudienceDraft {
  const group = groups[0];
  const segment = group?.segments[0] ?? null;
  return { group: group?.key ?? "", segment: segment?.key ?? "all", days: dayText(segment), planId: "", minWallet: "", notice: false };
}

/** Choosing a card resets the day window to that segment's default; the plan and wallet filters stay. */
export function chooseSegment(draft: AudienceDraft, groups: readonly SegmentGroup[], key: string): AudienceDraft {
  const segment = findSegment(groups, key);
  if (!segment) return draft;
  return { ...draft, segment: segment.key, days: dayText(segment) };
}

/** Switching the group bar selects the new group's first card, unless the chosen card already belongs to it. */
export function chooseGroup(draft: AudienceDraft, groups: readonly SegmentGroup[], key: string): AudienceDraft {
  const group = groups.find((item) => item.key === key);
  if (!group) return draft;
  if (group.segments.some((segment) => segment.key === draft.segment)) return { ...draft, group: group.key };
  const first = group.segments[0];
  return first ? { ...chooseSegment(draft, groups, first.key), group: group.key } : { ...draft, group: group.key };
}

/**
 * The audience fields shared by the live count (query string) and the send (form): the days only for a segment
 * with a day window, the plan and wallet only where filters apply, the notice only where the server allows it.
 */
export function audienceParams(draft: AudienceDraft, data: Pick<GroupMessageData, "segment_groups" | "notice_allowed">): URLSearchParams {
  const params = new URLSearchParams();
  const segment = findSegment(data.segment_groups, draft.segment);
  params.set("segment", draft.segment);
  const days = draft.days.trim();
  if (segment && segment.days > 0 && days) params.set("days", days);
  const plan = draft.planId.trim();
  if (segment?.filters && plan) params.set("plan_id", plan);
  const wallet = draft.minWallet.trim();
  if (segment?.filters && wallet) params.set("min_wallet", wallet);
  if (data.notice_allowed && draft.notice) params.set("notice", "1");
  return params;
}

/** How many people a send reaches: a shop's cap trims the audience. */
export function reachCount(count: number, limit: number | null): number {
  return limit && limit > 0 ? Math.min(count, limit) : count;
}
