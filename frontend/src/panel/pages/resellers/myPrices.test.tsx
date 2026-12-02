import { toast } from "@heroui/react";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppToastProvider } from "@/components/feedback/AppToast";

const get = vi.fn();
const send = vi.fn();
const ask = vi.fn();

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelGet: (path: string) => get(path), panelSend: (method: string, path: string, body?: unknown) => send(method, path, body) };
});
vi.mock("../../core/confirm", () => ({ confirm: (message: string, options: unknown) => ask(message, options) }));
vi.mock("../../layout/PanelShell", () => ({ PanelShell: ({ children }: { children: React.ReactNode }) => <>{children}</> }));

import { PanelError } from "../../core/api";
import { MyPricesPage, planSummary } from "./MyPricesPage";
import type { MyPrices } from "./termsTypes";

function prices(patch: Partial<MyPrices> = {}): MyPrices {
  return {
    plans: [
      { plan_id: 1, name: "ماهانه", duration_days: 30, data_limit_gb: 50, owner_price: 100_000, my_cost: 90_000, sale_price: 100_000, is_custom_price: false },
      { plan_id: 2, name: "سه‌ماهه", duration_days: 90, data_limit_gb: null, owner_price: 250_000, my_cost: 225_000, sale_price: 300_000, is_custom_price: true },
    ],
    standing: { mode: "level", percent: 10, month_key: "1405-08", monthly_total: 800_000, level_id: 1, level_title: "نقره‌ای", next_level_min: 1_000_000, next_level_percent: 15 },
    wallet_balance: 450_000,
    ...patch,
  };
}

beforeEach(() => {
  get.mockReset();
  send.mockReset();
  ask.mockReset();
  ask.mockResolvedValue(true);
});

afterEach(() => {
  cleanup();
  toast.clear();
});

function mount() {
  return render(
    <>
      <AppToastProvider />
      <MyPricesPage />
    </>,
  );
}

async function openEditor(ui: ReturnType<typeof userEvent.setup>, plan: string) {
  const card = (await screen.findByText(plan)).closest("li") as HTMLElement;
  await ui.click(within(card).getByRole("button", { name: "ویرایش قیمت" }));
  return screen.findByRole("textbox", { name: /قیمت فروش به مشتری/ });
}

describe("«قیمت‌های من»", () => {
  it("shows the wallet with a link to the wallet page, this month's purchases, the percent, the level and what is left", async () => {
    get.mockResolvedValue(prices());
    mount();
    await screen.findByText("ماهانه");
    expect(get).toHaveBeenCalledWith("/api/panel/my-prices");
    expect(screen.getByText("۴۵۰٬۰۰۰ تومان")).toBeTruthy();
    expect(screen.getByRole("link", { name: "شارژ کیف پول" }).getAttribute("href")).toBe("/my-subscription/wallet");
    expect(screen.getByText("۸۰۰٬۰۰۰ تومان")).toBeTruthy();
    expect(screen.getByText("۱۰٪")).toBeTruthy();
    expect(screen.getByText("۲۰۰٬۰۰۰ تومان")).toBeTruthy();
  });

  it("says a fixed percent does not change, and has no «next level» tile", async () => {
    get.mockResolvedValue(prices({ standing: { mode: "fixed", percent: 20, month_key: "1405-08", monthly_total: 0, level_id: null, level_title: null, next_level_min: null, next_level_percent: null } }));
    mount();
    await screen.findByText("ماهانه");
    expect(screen.getByText(/ثابت/, { selector: "p" })).toBeTruthy();
    expect(screen.queryByText("تا سطح بعدی")).toBeNull();
  });

  it("says the top level is reached when there is no next level", async () => {
    get.mockResolvedValue(prices({ standing: { mode: "level", percent: 25, month_key: "1405-08", monthly_total: 9_000_000, level_id: 3, level_title: "طلایی", next_level_min: null, next_level_percent: null } }));
    mount();
    await screen.findByText("ماهانه");
    expect(screen.getByText(/بالاترین سطح/)).toBeTruthy();
  });

  it("lists each plan with its duration, volume, the Owner price, the cost and the sale price, marking a price equal to the Owner's", async () => {
    get.mockResolvedValue(prices());
    mount();
    const monthly = (await screen.findByText("ماهانه")).closest("li") as HTMLElement;
    expect(within(monthly).getByText("۳۰ روز · ۵۰ گیگ")).toBeTruthy();
    expect(within(monthly).getByText("برابر قیمت مالک")).toBeTruthy();
    expect(within(monthly).getByText("۹۰٬۰۰۰ تومان")).toBeTruthy();
    const quarterly = screen.getByText("سه‌ماهه").closest("li") as HTMLElement;
    expect(within(quarterly).getByText("۹۰ روز · نامحدود")).toBeTruthy();
    expect(within(quarterly).getByText("قیمت من")).toBeTruthy();
    expect(planSummary({ duration_days: 7, data_limit_gb: 0 })).toBe("۷ روز · نامحدود");
  });

  it("shows an empty state when the Owner selected no plan, and the retry of a failed load", async () => {
    get.mockResolvedValueOnce(prices({ plans: [] }));
    mount();
    expect(await screen.findByText("پلنی برای فروش در دسترس نیست")).toBeTruthy();
    cleanup();
    get.mockRejectedValueOnce(new Error("اتصال برقرار نشد"));
    const ui = userEvent.setup();
    mount();
    await screen.findByText("اتصال برقرار نشد");
    get.mockResolvedValue(prices());
    await ui.click(screen.getByRole("button", { name: "تلاش دوباره" }));
    await screen.findByText("ماهانه");
  });

  it("shows the margin while typing and warns, without blocking, when the price is under the cost", async () => {
    get.mockResolvedValue(prices());
    send.mockResolvedValue({ plan_id: 1, sale_price: 80_000 });
    const ui = userEvent.setup();
    mount();
    const box = await openEditor(ui, "ماهانه");
    await ui.clear(box);
    await ui.type(box, "120000");
    expect(await screen.findByText(/سود هر فروش/)).toBeTruthy();
    expect(screen.getByText("۳۰٬۰۰۰ تومان")).toBeTruthy();
    await ui.clear(box);
    await ui.type(box, "80000");
    expect(await screen.findByText("زیر هزینهٔ شما")).toBeTruthy();
    const save = screen.getByRole("button", { name: "ذخیرهٔ قیمت" });
    expect(save.hasAttribute("disabled")).toBe(false);
    await ui.click(save);
    await waitFor(() => expect(send).toHaveBeenCalledWith("PUT", "/api/panel/my-prices/1", { sale_price: 80_000 }));
    await waitFor(() => expect(get.mock.calls.length).toBeGreaterThan(1));
  });

  it("refuses zero and an empty price before sending anything", async () => {
    get.mockResolvedValue(prices());
    const ui = userEvent.setup();
    mount();
    const box = await openEditor(ui, "ماهانه");
    await ui.clear(box);
    const save = screen.getByRole("button", { name: "ذخیرهٔ قیمت" });
    expect(save.hasAttribute("disabled") || save.getAttribute("aria-disabled") === "true").toBe(true);
    await ui.type(box, "0");
    expect(screen.getByRole("button", { name: "ذخیرهٔ قیمت" }).hasAttribute("disabled") || screen.getByRole("button", { name: "ذخیرهٔ قیمت" }).getAttribute("aria-disabled") === "true").toBe(true);
    expect(send).not.toHaveBeenCalled();
  });

  it("shows the server's refusal and keeps the editor open", async () => {
    get.mockResolvedValue(prices());
    send.mockRejectedValue(new PanelError("پلن یافت نشد", 404));
    const ui = userEvent.setup();
    mount();
    await openEditor(ui, "ماهانه");
    await ui.click(screen.getByRole("button", { name: "ذخیرهٔ قیمت" }));
    expect(await screen.findByText("پلن یافت نشد")).toBeTruthy();
    expect(screen.getByRole("textbox", { name: /قیمت فروش به مشتری/ })).toBeTruthy();
  });

  it("goes back to the Owner's price with null, after asking, and only for a custom price", async () => {
    get.mockResolvedValue(prices());
    send.mockResolvedValue({ plan_id: 2, sale_price: null });
    const ui = userEvent.setup();
    mount();
    const monthly = (await screen.findByText("ماهانه")).closest("li") as HTMLElement;
    expect(within(monthly).queryByRole("button", { name: "عملیات ماهانه" })).toBeNull();
    await ui.click(screen.getByRole("button", { name: "عملیات سه‌ماهه" }));
    await ui.click(await screen.findByRole("menuitem", { name: "بازگشت به قیمت مالک" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("PUT", "/api/panel/my-prices/2", { sale_price: null }));
    expect(ask).toHaveBeenCalledTimes(1);
  });
});
