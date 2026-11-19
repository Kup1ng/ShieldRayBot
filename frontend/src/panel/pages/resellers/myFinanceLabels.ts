import type { ChipColor } from "../../core/format";

export const TOPUP_STATUS_COLOR: Record<string, ChipColor> = { pending: "accent", approved: "success", rejected: "danger" };

/** A gateway or checkout link is opened only when it is a plain web address. */
export function safeWebLink(url: string | undefined): string | null {
  return url && /^https?:\/\//i.test(url) ? url : null;
}
