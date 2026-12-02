/** Filter state of the finance charts tab: kept in the address, sent to every chart as one query string. */

import { useEffect, useState } from "react";

import { toLatinDigits } from "@/lib/digits";

import type { ChartName } from "./chartsTypes";

export const FILTER_KEYS = ["range", "shop", "plan", "cat", "method", "status", "customer"] as const;
export type FilterKey = (typeof FILTER_KEYS)[number];
export type ChartFilters = Record<FilterKey, string>;
export type NarrowingKey = Exclude<FilterKey, "range">;

/** Every query key this tab writes; the finance page drops them when another tab opens. */
export const CHART_QUERY_KEYS: readonly string[] = FILTER_KEYS;

export const FILTER_LABELS: Record<NarrowingKey, string> = {
  shop: "فروشگاه",
  plan: "پلن",
  cat: "دسته",
  method: "روش پرداخت",
  status: "وضعیت",
  customer: "مشتری",
};

const NARROWING: readonly NarrowingKey[] = ["shop", "plan", "cat", "method", "status", "customer"];

/** The order charts are laid out in; the server says which of them this staff member may load. */
export const CHART_ORDER: readonly ChartName[] = [
  "summary",
  "status",
  "methods",
  "kind",
  "cashflow",
  "average",
  "plans",
  "categories",
  "customers",
  "shops",
  "payments",
  "refunds",
];

/** Typing pauses this long before the customer filter reloads the charts. */
export const CUSTOMER_DEBOUNCE_MS = 450;

export function readFilters(get: (key: string) => string): ChartFilters {
  return Object.fromEntries(FILTER_KEYS.map((key) => [key, get(key).trim()])) as ChartFilters;
}

/** The query string of a chart request: only the filters that are set, ids in English digits. */
export function chartQuery(filters: ChartFilters): string {
  const params = new URLSearchParams();
  for (const key of FILTER_KEYS) {
    const value = filters[key].trim();
    if (!value) continue;
    // The customer may be a username, which stays as typed; everything else is an id or a fixed key.
    params.set(key, key === "customer" ? toLatinDigits(value) : toLatinDigits(value).replace(/\s/g, ""));
  }
  return params.toString();
}

export function chartPath(chart: ChartName, filters: ChartFilters): string {
  const query = chartQuery(filters);
  return `/api/panel/finance/charts/${chart}${query ? `?${query}` : ""}`;
}

export function activeFilters(filters: ChartFilters): NarrowingKey[] {
  return NARROWING.filter((key) => filters[key].trim() !== "");
}

/** «فیلتر پلن و وضعیت روی این نمودار اثر ندارد.» for set filters the chart cannot apply, else null. */
export function ignoredNotice(ignored: readonly string[], filters: ChartFilters): string | null {
  const names = activeFilters(filters)
    .filter((key) => ignored.includes(key))
    .map((key) => FILTER_LABELS[key]);
  if (!names.length) return null;
  const list = names.length === 1 ? names[0] : `${names.slice(0, -1).join("، ")} و ${names[names.length - 1]}`;
  return `فیلتر ${list} روی این نمودار اثر ندارد.`;
}

export function visibleCharts(allowed: readonly ChartName[]): ChartName[] {
  return CHART_ORDER.filter((chart) => allowed.includes(chart));
}

/** A patch for `useQuery().set` that clears every filter but the range. */
export function clearedFilters(): Record<string, null> {
  return Object.fromEntries(NARROWING.map((key) => [key, null]));
}

/** `value` once it has stopped changing for `delayMs`. */
export function useDebouncedValue<T>(value: T, delayMs: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), delayMs);
    return () => window.clearTimeout(timer);
  }, [value, delayMs]);
  return settled;
}
