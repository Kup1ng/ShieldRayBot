import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { bucketLabel, bucketTitle, rankRows, seriesRows, sharePct, shortLabel, valueText } from "./chartsData";
import { activeFilters, chartPath, chartQuery, clearedFilters, ignoredNotice, readFilters, useDebouncedValue, visibleCharts, type ChartFilters } from "./chartsFilters";
import type { SeriesChart } from "./chartsTypes";

const none: ChartFilters = { range: "", shop: "", plan: "", cat: "", method: "", status: "", customer: "" };

describe("chart filters", () => {
  it("reads the filters from the address, trimmed", () => {
    const params = new URLSearchParams("range=90&plan= 3 &customer=%40ali&tab=charts");
    expect(readFilters((key) => params.get(key) ?? "")).toEqual({ ...none, range: "90", plan: "3", customer: "@ali" });
  });

  it("sends only the filters that are set, with ids in English digits", () => {
    expect(chartQuery(none)).toBe("");
    expect(chartQuery({ ...none, range: "۹۰", plan: "۱۲", method: "card" })).toBe("range=90&plan=12&method=card");
    expect(chartQuery({ ...none, customer: "  ۹۰۰۱ " })).toBe("customer=9001");
    expect(chartQuery({ ...none, customer: "@Ali_Shop" })).toBe("customer=%40Ali_Shop");
  });

  it("builds the chart address", () => {
    expect(chartPath("status", none)).toBe("/api/panel/finance/charts/status");
    expect(chartPath("plans", { ...none, shop: "platform", status: "waiting" })).toBe("/api/panel/finance/charts/plans?shop=platform&status=waiting");
  });

  it("counts the narrowing filters but not the range", () => {
    expect(activeFilters({ ...none, range: "7" })).toEqual([]);
    expect(activeFilters({ ...none, range: "7", plan: "1", customer: "x" })).toEqual(["plan", "customer"]);
    expect(clearedFilters()).toEqual({ shop: null, plan: null, cat: null, method: null, status: null, customer: null });
  });

  it("names the set filters a chart cannot apply", () => {
    expect(ignoredNotice(["plan", "status"], none)).toBeNull();
    expect(ignoredNotice(["plan", "status"], { ...none, method: "card" })).toBeNull();
    expect(ignoredNotice(["plan", "status"], { ...none, plan: "1" })).toBe("فیلتر پلن روی این نمودار اثر ندارد.");
    expect(ignoredNotice(["cat", "plan", "status"], { ...none, plan: "1", cat: "2", status: "waiting" })).toBe("فیلتر پلن، دسته و وضعیت روی این نمودار اثر ندارد.");
  });

  it("lays out only the charts the server allows, in a fixed order", () => {
    expect(visibleCharts(["refunds", "summary", "shops", "status"])).toEqual(["summary", "status", "shops", "refunds"]);
  });
});

describe("debounced value", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("settles only after typing pauses", () => {
    vi.useFakeTimers();
    const { result, rerender } = renderHook(({ value }) => useDebouncedValue(value, 400), { initialProps: { value: "" } });
    rerender({ value: "9" });
    act(() => vi.advanceTimersByTime(200));
    rerender({ value: "90" });
    act(() => vi.advanceTimersByTime(300));
    expect(result.current).toBe("");
    act(() => vi.advanceTimersByTime(100));
    expect(result.current).toBe("90");
  });
});

describe("chart data", () => {
  const chart: SeriesChart = {
    chart: "status",
    type: "series",
    ignored: [],
    has_data: true,
    unit: "count",
    step_days: 7,
    total: 5,
    buckets: [
      { start: "2026-10-04", end: "2026-10-10" },
      { start: "2026-10-11", end: "2026-10-11" },
    ],
    series: [
      { key: "delivered", label: "تحویل‌شده", values: [1, 2], total: 3 },
      { key: "cancelled", label: "لغوشده", values: [2], total: 2 },
    ],
  };

  it("labels bars with Persian calendar days", () => {
    expect(bucketLabel(chart.buckets[1])).toBe("۱۹ مهر");
    expect(bucketTitle(chart.buckets[1])).toBe("۱۹ مهر");
    expect(bucketTitle(chart.buckets[0])).toBe("۱۲ مهر تا ۱۸ مهر");
  });

  it("puts every series under its key, a missing value as zero", () => {
    expect(seriesRows(chart)).toEqual([
      { label: "۱۲ مهر", title: "۱۲ مهر تا ۱۸ مهر", delivered: 1, cancelled: 2 },
      { label: "۱۹ مهر", title: "۱۹ مهر", delivered: 2, cancelled: 0 },
    ]);
  });

  it("formats values and shares in Persian digits", () => {
    expect(valueText("amount", 150000)).toBe("۱۵۰٬۰۰۰ تومان");
    expect(valueText("count", 1200)).toBe("۱٬۲۰۰");
    expect(sharePct(1, 3)).toBe(33);
    expect(sharePct(5, 0)).toBe(0);
  });

  it("ranks by the chosen metric and shortens long names", () => {
    const rows = [{ id: 1, label: "پلن", count: 4, amount: 900 }];
    expect(rankRows(rows, "amount")[0].value).toBe(900);
    expect(rankRows(rows, "count")[0].value).toBe(4);
    expect(shortLabel("ا".repeat(30))).toHaveLength(18);
    expect(shortLabel("کوتاه")).toBe("کوتاه");
  });
});
