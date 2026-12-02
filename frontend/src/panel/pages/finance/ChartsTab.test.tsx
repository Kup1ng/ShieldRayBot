import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelGet: (path: string) => get(path) };
});

import { ChartsTab } from "./ChartsTab";
import type { ChartsOverview } from "./chartsTypes";

const overview: ChartsOverview = {
  charts: ["summary", "status", "plans", "refunds"],
  owner_view: false,
  ranges: [7, 30, 90, 180, 365],
  default_range: 30,
  max_days: 366,
  today: "2026-10-17",
  shops: [],
  plans: [{ id: "1", label: "ماهانه" }],
  categories: [],
  methods: [{ id: "card", label: "کارت به کارت" }],
  statuses: [{ id: "waiting", label: "در انتظار پرداخت" }],
};

const summary = { chart: "summary", type: "summary", ignored: [], has_data: true, orders: 12, delivered: 9, sales: 450000, sales_count: 9, average: 50000, conversion_pct: 75, refunds: 0, topups: null };
const emptyPlans = { chart: "plans", type: "rank", ignored: [], has_data: false, by_amount: [], by_count: [] };
const refunds = {
  chart: "refunds",
  type: "series",
  ignored: ["method", "status"],
  has_data: true,
  unit: "count",
  step_days: 1,
  total: 1,
  buckets: [{ start: "2026-10-17", end: "2026-10-17" }],
  series: [
    { key: "requests", label: "درخواست لغو", values: [1], total: 1 },
    { key: "approved", label: "لغو تأییدشده", values: [0], total: 0 },
  ],
  refunds: { label: "مبلغ برگشتی به کیف پول", values: [0], total: 0 },
};

function answer(path: string): Promise<unknown> {
  if (path === "/api/panel/finance/charts") return Promise.resolve(overview);
  if (path.startsWith("/api/panel/finance/charts/summary")) return Promise.resolve(summary);
  if (path.startsWith("/api/panel/finance/charts/status")) return Promise.reject(new Error("بارگذاری این نمودار انجام نشد؛ دوباره تلاش کنید."));
  if (path.startsWith("/api/panel/finance/charts/plans")) return Promise.resolve(emptyPlans);
  if (path.startsWith("/api/panel/finance/charts/refunds")) return Promise.resolve(refunds);
  if (path.startsWith("/api/panel/finance/charts/customer")) return Promise.resolve({ found: true, valid: true, id: 3, name: "علی" });
  return Promise.reject(new Error(`unexpected ${path}`));
}

function card(title: string): HTMLElement {
  const heading = screen.getByRole("heading", { name: title });
  const section = heading.closest("section");
  if (!section) throw new Error(`no card for ${title}`);
  return section;
}

beforeEach(() => {
  get.mockReset();
  get.mockImplementation(answer);
  window.history.replaceState(null, "", "/finance?tab=charts");
});

afterEach(() => {
  cleanup();
});

describe("finance charts tab", () => {
  it("shows each chart's own state: figures, an error with retry, and an empty message", async () => {
    render(<ChartsTab />);
    expect(await screen.findByText("۱۲")).toBeTruthy();
    expect(screen.getByText("۴۵۰٬۰۰۰ تومان")).toBeTruthy();
    expect(screen.queryByText("شارژ کیف پول"), "no top-up tile without the payments right").toBeNull();
    await waitFor(() => expect(within(card("سفارش‌ها بر اساس وضعیت")).getByText("بارگذاری انجام نشد")).toBeTruthy());
    expect(within(card("سفارش‌ها بر اساس وضعیت")).getByRole("button", { name: /تلاش دوباره/ })).toBeTruthy();
    await waitFor(() => expect(within(card("پلن‌های پرفروش")).getByText("در این بازه پلنی فروخته نشده است.")).toBeTruthy());
    expect(screen.queryByLabelText("فروشگاه"), "a shop's staff get no shop picker").toBeNull();
  });

  it("sends a picked filter to every chart and says which charts cannot use it", async () => {
    const ui = userEvent.setup();
    render(<ChartsTab />);
    await screen.findByText("۱۲");
    await ui.click(screen.getByRole("radio", { name: "۹۰ روز" }));
    await waitFor(() => expect(get).toHaveBeenCalledWith("/api/panel/finance/charts/summary?range=90"));
    window.history.replaceState(null, "", "/finance?tab=charts&range=90&status=waiting");
    window.dispatchEvent(new PopStateEvent("popstate"));
    await waitFor(() => expect(get).toHaveBeenCalledWith("/api/panel/finance/charts/refunds?range=90&status=waiting"));
    await waitFor(() => expect(within(card("لغو سرویس و بازپرداخت")).getByText("فیلتر وضعیت روی این نمودار اثر ندارد.")).toBeTruthy());
    expect(within(card("پلن‌های پرفروش")).getByText(/سفارش‌های با وضعیت انتخاب‌شده/)).toBeTruthy();
    expect(screen.getByRole("button", { name: /پاک کردن فیلترها/ })).toBeTruthy();
  });

  it("waits for a pause in typing before filtering by customer, then names the customer", async () => {
    const ui = userEvent.setup();
    render(<ChartsTab />);
    await screen.findByText("۱۲");
    const box = screen.getByRole("searchbox", { name: "مشتری" });
    await ui.type(box, "۹۰۰۱");
    expect(get.mock.calls.some(([path]) => String(path).includes("customer=90"))).toBe(false);
    await waitFor(() => expect(get).toHaveBeenCalledWith("/api/panel/finance/charts/summary?customer=9001"), { timeout: 2000 });
    expect(get.mock.calls.filter(([path]) => String(path).startsWith("/api/panel/finance/charts/summary?customer=")).length).toBe(1);
    expect(await screen.findByText("مشتری: علی")).toBeTruthy();
    expect(new URLSearchParams(window.location.search).get("customer")).toBe("9001");
  });
});
