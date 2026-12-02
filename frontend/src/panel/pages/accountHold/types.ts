/** Account-hold JSON of the customer and reseller screens (app/services/account_hold_payload.py). */

export type HoldOp = "disable" | "enable";
export type HoldStatus = "applying" | "held" | "releasing";
export type HoldKind = "customer" | "shop";

/** The open hold of a list row; null when the row has none (or the staff member may not act on it). */
export type RowHold = { status: HoldStatus; releasable: boolean };

/** The two fields every user and reseller list row carries. */
export type HoldRowFields = { account_hold?: RowHold | null; account_hold_ops?: HoldOp[] };

export type HoldDetail = {
  status: HoldStatus;
  reason: string;
  actor: string;
  /** Services this hold turned off. */
  turned_off: number;
  /** Services that were off already; they stay off on release. */
  already_off: number;
  /** Services still queued for the panel. */
  waiting: number;
  releasable: boolean;
};

/** The section of a customer or reseller screen; null on the screen means the staff member may not use it. */
export type HoldPanel = { scope: "platform" | "shop"; ops: HoldOp[]; hold: HoldDetail | null };

/** What an action needs to know about its target. */
export type HoldTarget = { kind: HoldKind; id: number; name: string };
