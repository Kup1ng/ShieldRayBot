"use client";

/** The chart bodies of the finance charts tab: stacked bars over time, a trend line, ranked bars, a split and a funnel. */

import { ChartTooltip } from "@heroui-pro/react";
import { AreaChart } from "@heroui-pro/react/area-chart";
import { BarChart } from "@heroui-pro/react/bar-chart";
import { PieChart } from "@heroui-pro/react/pie-chart";
import { useId, useMemo } from "react";

import { fa, toman } from "../../core/format";
import { StatTile } from "../../ui/Page";
import type { FunnelChart, RankChart, SeriesChart, SplitChart, SummaryChart } from "./chartsTypes";
import { axisText, rankRows, seriesColor, seriesRows, sharePct, shortLabel, valueText, type RankMetric, type SeriesRow } from "./chartsData";

const PLOT_HEIGHT = 240;
const RANK_ROW_HEIGHT = 34;
const PLOT_MARGIN = { top: 8, right: 4, bottom: 0, left: 4 };

type TooltipProps = {
  active?: boolean;
  label?: string | number;
  payload?: readonly { value?: unknown; name?: unknown; payload?: unknown }[];
};

type LegendItem = { key: string; label: string; color: string; value: string };

/** Colour, name and figure of every series, under the plot. */
export function ChartLegend({ items }: { items: LegendItem[] }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-2 text-xs text-muted">
      {items.map((item) => (
        <li key={item.key} className="flex items-center gap-1.5 whitespace-nowrap">
          <i aria-hidden className="inline-block size-2.5 rounded-full" style={{ background: item.color }} />
          {item.label}
          <span className="num font-medium text-foreground">
            {item.value}
          </span>
        </li>
      ))}
    </ul>
  );
}

function seriesLegend(chart: SeriesChart): LegendItem[] {
  return chart.series.map((line, index) => ({ key: line.key, label: line.label, color: seriesColor(index), value: valueText(chart.unit, line.total) }));
}

function plotLabel(title: string, chart: SeriesChart): string {
  const parts = chart.series.map((line) => `${line.label} ${valueText(chart.unit, line.total)}`);
  return `${title}: ${parts.join("، ")}`;
}

/** Bars over time, one colour per series; stacked when the series add up to a whole. */
export function SeriesBars({ title, chart, stacked }: { title: string; chart: SeriesChart; stacked: boolean }) {
  const rows = useMemo(() => seriesRows(chart), [chart]);
  const top = chart.series.length - 1;
  const tooltip = ({ active, payload }: TooltipProps) => {
    const row = payload?.[0]?.payload as SeriesRow | undefined;
    if (!active || !row) return null;
    const sum = chart.series.reduce((total, line) => total + Number(row[line.key] ?? 0), 0);
    return (
      <ChartTooltip>
        <ChartTooltip.Header>{row.title}</ChartTooltip.Header>
        {chart.series.map((line, index) => (
          <ChartTooltip.Item key={line.key}>
            <ChartTooltip.Indicator color={seriesColor(index)} />
            <ChartTooltip.Label>{line.label}</ChartTooltip.Label>
            <ChartTooltip.Value>{valueText(chart.unit, Number(row[line.key] ?? 0))}</ChartTooltip.Value>
          </ChartTooltip.Item>
        ))}
        {stacked && chart.series.length > 1 ? (
          <ChartTooltip.Item>
            <ChartTooltip.Label>جمع</ChartTooltip.Label>
            <ChartTooltip.Value>{valueText(chart.unit, sum)}</ChartTooltip.Value>
          </ChartTooltip.Item>
        ) : null}
      </ChartTooltip>
    );
  };
  return (
    <>
      {/* The oldest bar sits at the right edge, as Persian text reads. */}
      <div dir="ltr" className="num w-full" role="img" aria-label={plotLabel(title, chart)}>
        <BarChart data={rows} height={PLOT_HEIGHT} margin={PLOT_MARGIN}>
          <BarChart.Grid vertical={false} />
          <BarChart.XAxis dataKey="label" reversed tickMargin={8} minTickGap={12} />
          <BarChart.YAxis orientation="right" width={chart.unit === "amount" ? 64 : 40} allowDecimals={false} tickFormatter={(value: number) => axisText(chart.unit, value)} />
          {chart.series.map((line, index) => (
            <BarChart.Bar
              key={line.key}
              dataKey={line.key}
              name={line.label}
              fill={seriesColor(index)}
              stackId={stacked ? "total" : undefined}
              radius={!stacked || index === top ? [6, 6, 0, 0] : 0}
              maxBarSize={stacked ? 28 : 16}
            />
          ))}
          <BarChart.Tooltip content={tooltip} />
        </BarChart>
      </div>
      <ChartLegend items={seriesLegend(chart)} />
    </>
  );
}

/** The average sale per bar as a line, with the number of sales in the tooltip. */
export function AverageArea({ title, chart }: { title: string; chart: SeriesChart }) {
  const rows = useMemo(() => seriesRows(chart), [chart]);
  const gradient = `avg-${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const key = chart.series[0]?.key ?? "average";
  const tooltip = ({ active, payload }: TooltipProps) => {
    const row = payload?.[0]?.payload as SeriesRow | undefined;
    if (!active || !row) return null;
    return (
      <ChartTooltip>
        <ChartTooltip.Header>{row.title}</ChartTooltip.Header>
        <ChartTooltip.Item>
          <ChartTooltip.Indicator color={seriesColor(0)} />
          <ChartTooltip.Label>{title}</ChartTooltip.Label>
          <ChartTooltip.Value>{toman(Number(row[key] ?? 0))}</ChartTooltip.Value>
        </ChartTooltip.Item>
        <ChartTooltip.Item>
          <ChartTooltip.Label>فروش</ChartTooltip.Label>
          <ChartTooltip.Value>{fa(Number(row.count ?? 0))}</ChartTooltip.Value>
        </ChartTooltip.Item>
      </ChartTooltip>
    );
  };
  return (
    <>
      <p className="text-sm text-muted">
        میانگین کل بازه:{" "}
        <strong className="num font-semibold text-foreground">
          {toman(chart.total)}
        </strong>
      </p>
      <div dir="ltr" className="num w-full" role="img" aria-label={`${title}: ${toman(chart.total)}`}>
        <AreaChart data={rows} height={PLOT_HEIGHT} margin={PLOT_MARGIN}>
          <defs>
            <linearGradient id={gradient} x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" stopColor={seriesColor(0)} stopOpacity={0.28} />
              <stop offset="100%" stopColor={seriesColor(0)} stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <AreaChart.Grid vertical={false} />
          <AreaChart.XAxis dataKey="label" reversed tickMargin={8} minTickGap={12} />
          <AreaChart.YAxis orientation="right" width={64} tickFormatter={(value: number) => axisText("amount", value)} />
          <AreaChart.Area dataKey={key} name={title} type="monotone" stroke={seriesColor(0)} strokeWidth={2} fill={`url(#${gradient})`} dot={false} />
          <AreaChart.Tooltip content={tooltip} />
        </AreaChart>
      </div>
    </>
  );
}

/** Horizontal bars of a ranked list (plans, customers, shops), longest first, growing from the right. */
export function RankBars({ title, chart, metric }: { title: string; chart: RankChart; metric: RankMetric }) {
  const rows = rankRows(metric === "amount" ? chart.by_amount : chart.by_count, metric);
  const tooltip = ({ active, payload }: TooltipProps) => {
    const row = payload?.[0]?.payload as (typeof rows)[number] | undefined;
    if (!active || !row) return null;
    return (
      <ChartTooltip>
        <ChartTooltip.Header>{row.label}</ChartTooltip.Header>
        <ChartTooltip.Item>
          <ChartTooltip.Indicator color={seriesColor(0)} />
          <ChartTooltip.Label>مبلغ</ChartTooltip.Label>
          <ChartTooltip.Value>{toman(row.amount)}</ChartTooltip.Value>
        </ChartTooltip.Item>
        <ChartTooltip.Item>
          <ChartTooltip.Label>تعداد</ChartTooltip.Label>
          <ChartTooltip.Value>{fa(row.count)}</ChartTooltip.Value>
        </ChartTooltip.Item>
      </ChartTooltip>
    );
  };
  const label = rows.map((row) => `${row.label} ${valueText(metric, row.value)}`).join("، ");
  return (
    <div dir="ltr" className="num w-full" role="img" aria-label={`${title}: ${label}`}>
      <BarChart data={rows} height={rows.length * RANK_ROW_HEIGHT + 16} layout="vertical" margin={PLOT_MARGIN}>
        <BarChart.XAxis type="number" reversed hide />
        <BarChart.YAxis type="category" dataKey="label" orientation="right" width={124} interval={0} tickFormatter={(value: string) => shortLabel(String(value))} />
        <BarChart.Bar dataKey="value" name={title} fill={seriesColor(0)} radius={[6, 0, 0, 6]} barSize={16} />
        <BarChart.Tooltip content={tooltip} />
      </BarChart>
    </div>
  );
}

/** A donut of the sales split (categories) with each part's share beside it. */
export function SplitDonut({ title, chart, metric }: { title: string; chart: SplitChart; metric: RankMetric }) {
  const total = metric === "amount" ? chart.amount : chart.count;
  const rows = rankRows(chart.rows, metric).filter((row) => row.value > 0);
  const tooltip = ({ active, payload }: TooltipProps) => {
    const row = payload?.[0]?.payload as (typeof rows)[number] | undefined;
    if (!active || !row) return null;
    return (
      <ChartTooltip>
        <ChartTooltip.Item>
          <ChartTooltip.Label>{row.label}</ChartTooltip.Label>
          <ChartTooltip.Value>
            {valueText(metric, row.value)} · {fa(sharePct(row.value, total))}٪
          </ChartTooltip.Value>
        </ChartTooltip.Item>
      </ChartTooltip>
    );
  };
  const items = rows.map((row, index) => ({ key: `${row.label}-${index}`, label: row.label, color: seriesColor(index), value: `${valueText(metric, row.value)} · ${fa(sharePct(row.value, total))}٪` }));
  return (
    <div className="grid items-center gap-4 sm:grid-cols-2">
      <div dir="ltr" role="img" aria-label={`${title}: ${items.map((item) => `${item.label} ${item.value}`).join("، ")}`}>
        <PieChart height={200}>
          <PieChart.Pie data={rows} dataKey="value" nameKey="label" innerRadius="62%" outerRadius="92%" paddingAngle={2} strokeWidth={0} cornerRadius={6}>
            {rows.map((row, index) => (
              <PieChart.Cell key={`${row.label}-${index}`} fill={seriesColor(index)} />
            ))}
          </PieChart.Pie>
          <PieChart.Tooltip content={tooltip} />
        </PieChart>
      </div>
      <ul className="flex flex-col gap-2 text-sm">
        {items.map((item) => (
          <li key={item.key} className="flex items-center justify-between gap-3">
            <span className="flex min-w-0 items-center gap-2">
              <i aria-hidden className="inline-block size-2.5 shrink-0 rounded-full" style={{ background: item.color }} />
              <span className="truncate" title={item.label}>
                {item.label}
              </span>
            </span>
            <span className="num shrink-0 text-xs text-muted">
              {item.value}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Payments started against approved ones, per method, with the approval rate. */
export function FunnelBars({ title, chart }: { title: string; chart: FunnelChart }) {
  const rows = chart.rows.map((row) => ({ key: row.key, label: row.label, started: row.started, approved: row.approved }));
  const rateOf = (key: string) => chart.rows.find((row) => row.key === key)?.rate_pct ?? null;
  const tooltip = ({ active, payload }: TooltipProps) => {
    const row = payload?.[0]?.payload as (typeof rows)[number] | undefined;
    if (!active || !row) return null;
    return (
      <ChartTooltip>
        <ChartTooltip.Header>{row.label}</ChartTooltip.Header>
        <ChartTooltip.Item>
          <ChartTooltip.Indicator color={seriesColor(1)} />
          <ChartTooltip.Label>شروع‌شده</ChartTooltip.Label>
          <ChartTooltip.Value>{fa(row.started)}</ChartTooltip.Value>
        </ChartTooltip.Item>
        <ChartTooltip.Item>
          <ChartTooltip.Indicator color={seriesColor(0)} />
          <ChartTooltip.Label>تأییدشده</ChartTooltip.Label>
          <ChartTooltip.Value>
            {fa(row.approved)}
            {rateOf(row.key) === null ? "" : ` · ${fa(rateOf(row.key))}٪`}
          </ChartTooltip.Value>
        </ChartTooltip.Item>
      </ChartTooltip>
    );
  };
  const legend: LegendItem[] = [
    { key: "started", label: "شروع‌شده", color: seriesColor(1), value: fa(chart.started) },
    { key: "approved", label: "تأییدشده", color: seriesColor(0), value: fa(chart.approved) },
  ];
  return (
    <>
      <p className="text-sm text-muted">
        نرخ تأیید:{" "}
        <strong className="num font-semibold text-foreground">{chart.rate_pct === null ? "—" : `${fa(chart.rate_pct)}٪`}</strong>
      </p>
      <div dir="ltr" className="num w-full" role="img" aria-label={`${title}: ${fa(chart.started)} شروع‌شده، ${fa(chart.approved)} تأییدشده`}>
        <BarChart data={rows} height={PLOT_HEIGHT} margin={PLOT_MARGIN}>
          <BarChart.Grid vertical={false} />
          <BarChart.XAxis dataKey="label" reversed tickMargin={8} interval={0} />
          <BarChart.YAxis orientation="right" width={40} allowDecimals={false} tickFormatter={(value: number) => fa(value)} />
          <BarChart.Bar dataKey="started" name="شروع‌شده" fill={seriesColor(1)} radius={[6, 6, 0, 0]} maxBarSize={22} />
          <BarChart.Bar dataKey="approved" name="تأییدشده" fill={seriesColor(0)} radius={[6, 6, 0, 0]} maxBarSize={22} />
          <BarChart.Tooltip content={tooltip} />
        </BarChart>
      </div>
      <ChartLegend items={legend} />
    </>
  );
}

/** The headline figures of the range, as stat tiles. */
export function SummaryTiles({ data }: { data: SummaryChart }) {
  const conversion = data.conversion_pct === null ? "—" : `${fa(data.conversion_pct)}٪`;
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <StatTile icon="solar:bill-list-bold" tone="purple" label="سفارش ثبت‌شده" value={fa(data.orders)} />
      <StatTile icon="solar:cart-large-2-bold" tone="blue" label="فروش موفق" value={fa(data.delivered)} hint={`نرخ تبدیل ${conversion}`} />
      <StatTile icon="solar:wallet-money-bold" tone="green" label="مبلغ فروش" value={toman(data.sales)} />
      <StatTile icon="solar:chart-2-bold" tone="orange" label="میانگین هر فروش" value={toman(data.average)} />
      <StatTile icon="solar:restart-bold" tone="red" label="برگشت به کیف پول (لغو)" value={toman(data.refunds)} />
      {data.topups === null ? null : <StatTile icon="solar:wallet-bold" tone="teal" label="شارژ کیف پول" value={toman(data.topups)} />}
    </div>
  );
}
