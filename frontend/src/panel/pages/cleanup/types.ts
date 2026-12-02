/** Answer of /api/panel/service-cleanup (app/api/service_cleanup_pages.py). */

export type CleanupPolicy = {
  time_on: boolean;
  time_days: number;
  warn_first: number;
  warn_last: number;
  volume_on: boolean;
  volume_days: number;
};

/** Why due services are still here (app/services/service_cleanup_report.py). */
export type CleanupReason = {
  code: string;
  label: string;
  count: number;
  /** Local date (YYYY-MM-DD) of the latest failure; empty for a deliberate hold. */
  last_at: string;
  /** A failure needs attention (danger); the next run is info; a deliberate hold is neutral. */
  tone: "danger" | "info" | "neutral";
};

export type CleanupPreviewRow = {
  service_id: number;
  user_id: number;
  username: string;
  customer: string;
  /** Why the service is in the queue: «انقضا» or «اتمام حجم». */
  kind: string;
  /** Local date (YYYY-MM-DD) the expiry or volume end counts from. */
  since: string;
  /** Local date (YYYY-MM-DD) the service is deleted on. */
  deadline: string;
  days_left: number;
  /** A delete was tried and failed; the next try waits. */
  retrying: boolean;
  /** Why a row past its deadline is still here; null before the deadline. */
  reason: CleanupReason | null;
};

export type CleanupPreview = {
  cache_note: string;
  expired_total: number;
  volume_total: number;
  time_due_now: number;
  time_due_soon: number;
  volume_due_now: number;
  volume_due_soon: number;
  rows: CleanupPreviewRow[];
};

export type CleanupExemptRow = {
  service_id: number;
  user_id: number;
  username: string;
  customer: string;
};

export type ServiceCleanupData = {
  policy: CleanupPolicy;
  min_days: number;
  max_days: number;
  preview: CleanupPreview;
  exempt: CleanupExemptRow[];
  /** Last failures and, for services past their deadline, the first thing holding each back. */
  reasons: CleanupReason[];
};
