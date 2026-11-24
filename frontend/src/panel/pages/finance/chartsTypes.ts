/** Shapes of the finance charts endpoints (app/api/panel_finance_charts_api.py). */

export type ChartName =
  | "summary"
  | "status"
  | "kind"
  | "methods"
  | "average"
  | "cashflow"
  | "plans"
  | "categories"
  | "customers"
  | "shops"
  | "refunds"
  | "payments";

export type ChartOption = { id: string; label: string };

export type ChartsOverview = {
  charts: ChartName[];
  owner_view: boolean;
  ranges: number[];
  default_range: number;
  max_days: number;
  today: string;
  shops: ChartOption[];
  plans: ChartOption[];
  categories: ChartOption[];
  methods: ChartOption[];
  statuses: ChartOption[];
};

export type Bucket = { start: string; end: string };
export type SeriesLine = { key: string; label: string; values: number[]; total: number };

type ChartBase = { chart: ChartName; ignored: string[]; has_data: boolean };

export type SeriesChart = ChartBase & {
  type: "series";
  unit: "count" | "amount";
  step_days: number;
  buckets: Bucket[];
  series: SeriesLine[];
  /** The sum of every series; for the average chart, the average over the whole range. */
  total: number;
  /** Sales per bar (average chart only). */
  counts?: number[];
  /** Money returned to purses per bar (refunds chart only). */
  refunds?: { label: string; values: number[]; total: number };
};

export type RankRow = { id: number | null; label: string; count: number; amount: number };
export type RankChart = ChartBase & { type: "rank"; by_amount: RankRow[]; by_count: RankRow[] };
export type SplitChart = ChartBase & { type: "split"; rows: RankRow[]; count: number; amount: number };

export type FunnelRow = { key: string; label: string; started: number; approved: number; rate_pct: number | null };
export type FunnelChart = ChartBase & { type: "funnel"; rows: FunnelRow[]; started: number; approved: number; rate_pct: number | null };

export type SummaryChart = ChartBase & {
  type: "summary";
  orders: number;
  delivered: number;
  sales: number;
  sales_count: number;
  average: number;
  conversion_pct: number | null;
  refunds: number;
  topups: number | null;
};

export type CustomerLookup = { found: boolean; valid: boolean; id?: number; name?: string };
