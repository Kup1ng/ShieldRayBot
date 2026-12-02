/** Chart rows, labels and colours of the finance charts tab, built from the server's payloads. */

import { compactToman, fa, toman } from "../../core/format";
import type { Bucket, RankRow, SeriesChart } from "./chartsTypes";

/** One colour per series, in the order the server lists them; the accent shade comes first. */
export const CHART_COLORS = ["var(--chart-3)", "var(--chart-1)", "var(--chart-4)", "var(--chart-2)", "var(--chart-5)"] as const;

export function seriesColor(index: number): string {
  return CHART_COLORS[index % CHART_COLORS.length];
}

// The server sends Tehran calendar days; noon UTC keeps every time zone on the same date.
const DAY = new Intl.DateTimeFormat("fa-IR", { month: "short", day: "numeric", timeZone: "UTC" });

export function dayText(iso: string): string {
  const parsed = new Date(`${iso}T12:00:00Z`);
  return Number.isNaN(parsed.getTime()) ? iso : DAY.format(parsed);
}

/** Axis label of a bar: its first day. */
export function bucketLabel(bucket: Bucket): string {
  return dayText(bucket.start);
}

/** Tooltip title of a bar: the day, or «first تا last» for a week. */
export function bucketTitle(bucket: Bucket): string {
  return bucket.start === bucket.end ? dayText(bucket.start) : `${dayText(bucket.start)} تا ${dayText(bucket.end)}`;
}

export type SeriesRow = { label: string; title: string } & Record<string, number | string>;

/** One Recharts row per bar: the labels and every series' value under its key. */
export function seriesRows(chart: SeriesChart): SeriesRow[] {
  return chart.buckets.map((bucket, index) => {
    const row: SeriesRow = { label: bucketLabel(bucket), title: bucketTitle(bucket) };
    for (const line of chart.series) row[line.key] = line.values[index] ?? 0;
    if (chart.counts) row.count = chart.counts[index] ?? 0;
    return row;
  });
}

export type Unit = "count" | "amount";

/** A value as text: money with «تومان», a count grouped; Persian digits either way. */
export function valueText(unit: Unit, value: number): string {
  return unit === "amount" ? toman(value) : fa(value);
}

/** A short axis tick: «۴٫۸ میلیون» for money, a grouped count otherwise. */
export function axisText(unit: Unit, value: number): string {
  if (!value) return fa(0);
  return unit === "amount" ? compactToman(value) : fa(value);
}

/** Whole percent of `part` in `total`, 0 when there is no total. */
export function sharePct(part: number, total: number): number {
  return total > 0 ? Math.round((part * 100) / total) : 0;
}

export type RankMetric = "amount" | "count";

/** The ranked rows for the metric shown, as chart rows. */
export function rankRows(rows: RankRow[], metric: RankMetric): { label: string; value: number; amount: number; count: number }[] {
  return rows.map((row) => ({ label: row.label, value: metric === "amount" ? row.amount : row.count, amount: row.amount, count: row.count }));
}

const LABEL_MAX = 18;

/** A long name cut for an axis tick; the tooltip shows it whole. */
export function shortLabel(label: string): string {
  return label.length > LABEL_MAX ? `${label.slice(0, LABEL_MAX - 1)}…` : label;
}
