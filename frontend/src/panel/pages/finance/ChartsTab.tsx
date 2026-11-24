"use client";

/**
 * The «نمودارها» tab of the finance page: a filter bar over a grid of charts. Every chart loads on
 * its own, so one failed query shows an error in its own card and the rest of the page stays.
 */

import { Segment } from "@heroui-pro/react";
import { useCallback, useState, type ReactNode } from "react";

import { useJson, useQuery } from "../../core/data";
import { toman } from "../../core/format";
import { GlassSection } from "../../ui/Page";
import { EmptyBlock, ErrorBlock, Loadable, LoadingBlock } from "../../ui/States";
import { ChartsFilterBar, type FilterPatch } from "./ChartsFilterBar";
import { AverageArea, FunnelBars, RankBars, SeriesBars, SplitDonut, SummaryTiles } from "./chartsCards";
import type { RankMetric } from "./chartsData";
import { chartPath, ignoredNotice, readFilters, visibleCharts, type ChartFilters } from "./chartsFilters";
import type { ChartName, ChartsOverview, FunnelChart, RankChart, SeriesChart, SplitChart, SummaryChart } from "./chartsTypes";

type ChartData = SummaryChart | SeriesChart | RankChart | SplitChart | FunnelChart;

type Spec = {
  title: string;
  /** What the chart counts; `sales` charts say so, since a picked status changes what they count. */
  description: string;
  sales?: boolean;
  emptyText: string;
  wide?: boolean;
  /** Ranked and split charts switch between amount and count. */
  metric?: boolean;
};

const SALES_NOTE = "فقط فروش موفق (تحویل‌شده)";
const STATUS_NOTE = "سفارش‌های با وضعیت انتخاب‌شده";

const SPECS: Record<ChartName, Spec> = {
  summary: { title: "خلاصهٔ بازه", description: "سفارش، فروش، میانگین و بازپرداخت در بازهٔ انتخاب‌شده", emptyText: "در این بازه سفارشی ثبت نشده است.", wide: true },
  status: { title: "سفارش‌ها بر اساس وضعیت", description: "همهٔ سفارش‌های ثبت‌شده، به تفکیک وضعیت فعلی", emptyText: "در این بازه سفارشی ثبت نشده است.", wide: true },
  methods: { title: "فروش بر اساس روش پرداخت", description: "مبلغ", sales: true, emptyText: "در این بازه فروشی ثبت نشده است." },
  kind: { title: "خرید جدید و تمدید", description: "تعداد", sales: true, emptyText: "در این بازه فروشی ثبت نشده است." },
  cashflow: { title: "ورودی پول", description: "پرداخت مستقیم سفارش در برابر شارژ تأییدشدهٔ کیف پول", emptyText: "در این بازه پولی وارد نشده است." },
  average: { title: "میانگین هر فروش", description: "مبلغ", sales: true, emptyText: "در این بازه فروشی ثبت نشده است." },
  plans: { title: "پلن‌های پرفروش", description: "۱۰ پلن اول", sales: true, emptyText: "در این بازه پلنی فروخته نشده است.", metric: true },
  categories: { title: "سهم دسته‌ها", description: "دسته‌های پلن", sales: true, emptyText: "در این بازه فروشی ثبت نشده است.", metric: true },
  customers: { title: "مشتریان برتر", description: "۱۰ مشتری اول", sales: true, emptyText: "در این بازه خریدی ثبت نشده است.", metric: true },
  shops: { title: "مقایسهٔ فروشگاه‌ها", description: "فروشگاه اصلی و نمایندگان", sales: true, emptyText: "در این بازه فروشی ثبت نشده است.", metric: true },
  payments: { title: "پرداخت‌های شروع‌شده و تأییدشده", description: "پرداخت‌های سفارش‌های این بازه، به تفکیک روش", emptyText: "در این بازه پرداختی شروع نشده است." },
  refunds: { title: "لغو سرویس و بازپرداخت", description: "درخواست‌های لغو و مبلغ برگشتی به کیف پول", emptyText: "در این بازه درخواست لغوی ثبت نشده است." },
};

const STACKED: ReadonlySet<ChartName> = new Set(["status", "methods", "kind"]);

function describe(spec: Spec, filters: ChartFilters): string {
  if (!spec.sales) return spec.description;
  return `${spec.description} · ${filters.status ? STATUS_NOTE : SALES_NOTE}`;
}

function ChartBody({ name, data, metric }: { name: ChartName; data: ChartData; metric: RankMetric }): ReactNode {
  const title = SPECS[name].title;
  switch (data.type) {
    case "summary":
      return <SummaryTiles data={data} />;
    case "series":
      if (name === "average") return <AverageArea title={title} chart={data} />;
      return (
        <>
          <SeriesBars title={title} chart={data} stacked={STACKED.has(name)} />
          {data.refunds ? (
            <p className="text-sm text-muted">
              {data.refunds.label}:{" "}
              <strong className="num font-semibold text-foreground">
                {toman(data.refunds.total)}
              </strong>
            </p>
          ) : null}
        </>
      );
    case "rank":
      return <RankBars title={title} chart={data} metric={metric} />;
    case "split":
      return <SplitDonut title={title} chart={data} metric={metric} />;
    case "funnel":
      return <FunnelBars title={title} chart={data} />;
  }
}

function MetricSwitch({ value, onChange }: { value: RankMetric; onChange: (value: RankMetric) => void }) {
  return (
    <Segment size="sm" selectedKey={value} onSelectionChange={(key) => onChange(String(key) === "count" ? "count" : "amount")} aria-label="معیار نمودار">
      <Segment.Item id="amount">مبلغ</Segment.Item>
      <Segment.Item id="count">تعداد</Segment.Item>
    </Segment>
  );
}

/** One chart card with its own loading, error and empty states; a reload keeps the old chart, dimmed. */
function ChartCard({ name, filters }: { name: ChartName; filters: ChartFilters }) {
  const spec = SPECS[name];
  const [metric, setMetric] = useState<RankMetric>("amount");
  const state = useJson<ChartData>(chartPath(name, filters), { keepPrevious: true });
  const notice = state.data ? ignoredNotice(state.data.ignored, filters) : null;
  const refreshing = state.status === "loading" && state.data !== null;
  return (
    <GlassSection
      title={spec.title}
      description={describe(spec, filters)}
      actions={spec.metric ? <MetricSwitch value={metric} onChange={setMetric} /> : null}
      className={`min-w-0 ${spec.wide ? "lg:col-span-2" : ""}`}
    >
      {state.data ? (
        <div className={`flex flex-col gap-4 transition-opacity ${refreshing ? "opacity-60" : ""}`} aria-busy={refreshing}>
          {state.status === "error" ? <ErrorBlock message={state.message} onRetry={state.reload} /> : null}
          {notice ? <p className="text-xs text-muted">{notice}</p> : null}
          {state.data.has_data ? <ChartBody name={name} data={state.data} metric={metric} /> : <EmptyBlock icon="solar:chart-2-linear" title={spec.emptyText} />}
        </div>
      ) : state.status === "error" ? (
        <ErrorBlock message={state.message} onRetry={state.reload} />
      ) : (
        <LoadingBlock rows={1} height={name === "summary" ? "h-24" : "h-56"} />
      )}
    </GlassSection>
  );
}

function ChartsBody({ overview }: { overview: ChartsOverview }) {
  const query = useQuery();
  const filters = readFilters(query.get);
  const { set } = query;
  const onChange = useCallback((patch: FilterPatch) => set(patch, { replace: true }), [set]);
  return (
    <div className="flex flex-col gap-6">
      <ChartsFilterBar overview={overview} filters={filters} onChange={onChange} />
      <div className="grid gap-6 lg:grid-cols-2">
        {visibleCharts(overview.charts).map((name) => (
          <ChartCard key={name} name={name} filters={filters} />
        ))}
      </div>
    </div>
  );
}

export function ChartsTab() {
  const overview = useJson<ChartsOverview>("/api/panel/finance/charts");
  return (
    <Loadable state={overview} rows={4}>
      {(data) => <ChartsBody overview={data} />}
    </Loadable>
  );
}
