import { isOnHoldStatus, type Tone } from "../../ui/status";
import type { ServiceRow } from "./types";

/** Within this many days the service counts as running out of time. */
const DAYS_WARN = 3;
/** At or above this share of the volume used, the service counts as running out of volume. */
const USED_PCT_WARN = 80;
const USED_PCT_ENDED = 100;
const ENDED_STATUSES = new Set(["expired", "limited"]);

function finiteNumber(value: unknown): number | null {
  if (value === null || value === undefined || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

/** Colour for the volume left, on the same thresholds as the dot: red once used up, amber from 80% used. */
export function volumeTone(trafficPct: unknown): Tone {
  const usedPct = finiteNumber(trafficPct);
  if (usedPct === null) return "default";
  if (usedPct >= USED_PCT_ENDED) return "danger";
  return usedPct >= USED_PCT_WARN ? "warning" : "default";
}

/**
 * Green: active and fine. Yellow: close to the end of its time or volume (or both). Red: its time or
 * volume has run out (or both), or it was cancelled. Anything the panel did not report stays grey.
 */
export function serviceTone(s: ServiceRow): Tone {
  const status = String(s.status || "").toLowerCase();
  const days = finiteNumber(s.expire_days);
  const usedPct = finiteNumber(s.traffic_pct);
  if (s.is_cancelled || ENDED_STATUSES.has(status) || (usedPct !== null && usedPct >= USED_PCT_ENDED)) return "danger";
  if (status === "active" && days !== null && days <= 0) return "danger";
  if (s.cancellation_pending || status === "disabled" || isOnHoldStatus(status)) return "warning";
  if ((days !== null && days <= DAYS_WARN) || (usedPct !== null && usedPct >= USED_PCT_WARN)) return "warning";
  return status === "active" ? "success" : "default";
}

const DOT: Record<Tone, string> = {
  success: "bg-success",
  warning: "bg-warning",
  danger: "bg-danger",
  default: "bg-muted",
};

/** What the dot means, for screen readers and the tooltip-free status. */
export const DOT_LABEL: Record<Tone, string> = {
  success: "فعال",
  warning: "رو به اتمام",
  danger: "تمام‌شده",
  default: "وضعیت نامشخص",
};

/** The coloured status dot beside a service name (Figma "Service view" / "My services"); the only status shown. */
export function ServiceDot({ service }: { service: ServiceRow }) {
  const tone = serviceTone(service);
  return <span role="img" aria-label={DOT_LABEL[tone]} className={`size-2.5 shrink-0 rounded-full ${DOT[tone]}`} />;
}
