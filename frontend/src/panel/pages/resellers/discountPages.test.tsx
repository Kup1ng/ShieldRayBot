import { toast } from "@heroui/react";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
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
import { DiscountLevelsPage } from "./DiscountLevelsPage";
import { ResellerEditPage } from "./ResellerEditPage";
import { decisionAsk, ReviewChargesPage } from "./ReviewChargesPage";
import { ShopTermsDetail, ShopTermsEntry } from "./ShopTerms";
import type { ChargesAnswer, DiscountLevel, ReviewCharge, ShopTerms, Standing } from "./termsTypes";

const STANDING: Standing = { mode: "level", percent: 10, month_key: "1405-08", monthly_total: 800_000, level_id: 1, level_title: "نقره‌ای", next_level_min: 1_000_000, next_level_percent: 15 };

beforeEach(() => {
  get.mockReset();
  send.mockReset();
  ask.mockReset();
  ask.mockResolvedValue(true);
  window.history.replaceState(null, "", "/");
});

afterEach(() => {
  cleanup();
  toast.clear();
});

function mount(node: React.ReactNode) {
  return render(
    <>
      <AppToastProvider />
      {node}
    </>,
  );
}

const refused = (status: number, message: string) => new PanelError(message, status);

describe("discount levels page", () => {
  const SILVER: DiscountLevel = { id: 1, title: "نقره‌ای", min_monthly_amount: 1_000_000, discount_percent: 10 };

  it("lists the levels and says what they apply to", async () => {
    get.mockResolvedValue({ levels: [SILVER] });
    mount(<DiscountLevelsPage />);
    expect(await screen.findByText("نقره‌ای")).toBeTruthy();
    expect(screen.getByText(/«بر اساس سطح ماهانه»/, { selector: "p" })).toBeTruthy();
    expect(get).toHaveBeenCalledWith("/api/panel/reseller-levels");
  });

  it("shows an empty state that offers adding a level", async () => {
    get.mockResolvedValue({ levels: [] });
    mount(<DiscountLevelsPage />);
    expect(await screen.findByText("هنوز سطحی نساخته‌اید")).toBeTruthy();
    expect(screen.getAllByRole("button", { name: /افزودن سطح/ }).length).toBeGreaterThan(0);
  });

  it("shows the failed load with a retry", async () => {
    get.mockRejectedValueOnce(new Error("اتصال برقرار نشد"));
    const ui = userEvent.setup();
    mount(<DiscountLevelsPage />);
    await screen.findByText("اتصال برقرار نشد");
    get.mockResolvedValue({ levels: [SILVER] });
    await ui.click(screen.getByRole("button", { name: "تلاش دوباره" }));
    await screen.findByText("نقره‌ای");
  });

  it("keeps «ذخیرهٔ سطح» disabled until the title, the minimum and the percent are valid, then posts them", async () => {
    get.mockResolvedValue({ levels: [] });
    send.mockResolvedValue({ level: { ...SILVER, id: 2 } });
    const ui = userEvent.setup();
    mount(<DiscountLevelsPage />);
    await screen.findByText("هنوز سطحی نساخته‌اید");
    await ui.click(screen.getAllByRole("button", { name: /افزودن سطح/ })[0] as HTMLElement);
        await ui.type(await screen.findByRole("textbox", { name: /عنوان سطح/ }), "طلایی");
    await ui.type(screen.getByRole("textbox", { name: /حداقل خرید ماهانه/ }), "۲٬۰۰۰٬۰۰۰");
    await ui.type(screen.getByRole("textbox", { name: /درصد تخفیف/ }), "150");
    const submit = screen.getByRole("button", { name: "ذخیرهٔ سطح" });
    expect(submit.hasAttribute("disabled") || submit.getAttribute("aria-disabled") === "true").toBe(true);
    await ui.clear(screen.getByRole("textbox", { name: /درصد تخفیف/ }));
    await ui.type(screen.getByRole("textbox", { name: /درصد تخفیف/ }), "20");
    await ui.click(screen.getByRole("button", { name: "ذخیرهٔ سطح" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("POST", "/api/panel/reseller-levels", { title: "طلایی", min_monthly_amount: 2_000_000, discount_percent: 20 }));
  });

  it("shows the server's refusal inside the dialog and keeps it open", async () => {
    get.mockResolvedValue({ levels: [] });
    send.mockRejectedValue(refused(400, "سطحی با همین حداقل خرید ماهانه وجود دارد"));
    const ui = userEvent.setup();
    mount(<DiscountLevelsPage />);
    await screen.findByText("هنوز سطحی نساخته‌اید");
    await ui.click(screen.getAllByRole("button", { name: /افزودن سطح/ })[0] as HTMLElement);
    await ui.type(await screen.findByRole("textbox", { name: /عنوان سطح/ }), "طلایی");
    await ui.type(screen.getByRole("textbox", { name: /حداقل خرید ماهانه/ }), "1000000");
    await ui.type(screen.getByRole("textbox", { name: /درصد تخفیف/ }), "20");
    await ui.click(screen.getByRole("button", { name: "ذخیرهٔ سطح" }));
    expect(await screen.findByText("سطحی با همین حداقل خرید ماهانه وجود دارد")).toBeTruthy();
    expect(screen.getByRole("textbox", { name: /عنوان سطح/ })).toBeTruthy();
  });

  it("edits a level with PUT", async () => {
    get.mockResolvedValue({ levels: [SILVER] });
    send.mockResolvedValue({ level: SILVER });
    const ui = userEvent.setup();
    mount(<DiscountLevelsPage />);
    await screen.findByText("نقره‌ای");
    await ui.click(screen.getByRole("button", { name: "عملیات نقره‌ای" }));
    await ui.click(await screen.findByRole("menuitem", { name: "ویرایش" }));
    const percent = await screen.findByRole("textbox", { name: /درصد تخفیف/ });
    await ui.clear(percent);
    await ui.type(percent, "12");
    await ui.click(screen.getByRole("button", { name: "ذخیرهٔ سطح" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("PUT", "/api/panel/reseller-levels/1", { title: "نقره‌ای", min_monthly_amount: 1_000_000, discount_percent: 12 }));
  });

  it("asks what deleting does before it deletes, and deletes nothing when the dialog is declined", async () => {
    get.mockResolvedValue({ levels: [SILVER] });
    send.mockResolvedValue({ ok: true });
    const ui = userEvent.setup();
    mount(<DiscountLevelsPage />);
    await screen.findByText("نقره‌ای");
    ask.mockResolvedValueOnce(false);
    await ui.click(screen.getByRole("button", { name: "عملیات نقره‌ای" }));
    await ui.click(await screen.findByRole("menuitem", { name: "حذف" }));
    await waitFor(() => expect(ask).toHaveBeenCalledTimes(1));
    expect(send).not.toHaveBeenCalled();
    expect(ask.mock.calls[0]?.[1]).toMatchObject({ tone: "danger", description: expect.stringContaining("تخفیف سطح پایین‌تر") });

    await ui.click(screen.getByRole("button", { name: "عملیات نقره‌ای" }));
    await ui.click(await screen.findByRole("menuitem", { name: "حذف" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("DELETE", "/api/panel/reseller-levels/1", undefined));
  });
});

describe("charges awaiting a decision", () => {
  const CHARGE: ReviewCharge = { id: 7, order_id: 412, reseller_id: 30, reseller_name: "فروشگاه الف", kind: "renew", status: "review", list_amount: 200_000, percent: 10, charged_amount: 180_000, created_at: "2026-11-18T10:00:00Z" };

  it("lists each charge with the shop, the kind, the Owner price, the percent and the amount charged", async () => {
    get.mockResolvedValue({ charges: [CHARGE] } satisfies ChargesAnswer);
    mount(<ReviewChargesPage />);
    expect(await screen.findByRole("link", { name: "فروشگاه الف" })).toBeTruthy();
    expect(screen.getByText("تمدید")).toBeTruthy();
    expect(screen.getByText("۲۰۰٬۰۰۰ تومان")).toBeTruthy();
    expect(screen.getByText("۱۰٪")).toBeTruthy();
    expect(screen.getByText("۱۸۰٬۰۰۰ تومان")).toBeTruthy();
    expect(screen.getByRole("button", { name: "سرویس در پنل اعمال شده (قطعی شود)" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "اعمال نشده (برگشت به کیف پول نماینده)" })).toBeTruthy();
  });

  it("shows an empty state when nothing waits", async () => {
    get.mockResolvedValue({ charges: [] });
    mount(<ReviewChargesPage />);
    expect(await screen.findByText("هزینه‌ای منتظر تصمیم نیست")).toBeTruthy();
  });

  it("says the money effect of each decision in its confirmation", () => {
    expect(decisionAsk("settle", CHARGE).description).toContain("۱۸۰٬۰۰۰ تومان");
    expect(decisionAsk("settle", CHARGE).description).toContain("قطعی");
    expect(decisionAsk("refund", CHARGE).description).toContain("به کیف پول فروشگاه الف برمی‌گردد");
  });

  it("settles only after the confirmation, and sends applied=true", async () => {
    get.mockResolvedValue({ charges: [CHARGE] });
    send.mockResolvedValue({ ok: true });
    const ui = userEvent.setup();
    mount(<ReviewChargesPage />);
    ask.mockResolvedValueOnce(false);
    await ui.click(await screen.findByRole("button", { name: "سرویس در پنل اعمال شده (قطعی شود)" }));
    expect(send).not.toHaveBeenCalled();
    await ui.click(screen.getByRole("button", { name: "سرویس در پنل اعمال شده (قطعی شود)" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("POST", "/api/panel/reseller-charges/7/resolve", { applied: true }));
    await waitFor(() => expect(get.mock.calls.length).toBeGreaterThan(1));
  });

  it("refunds with applied=false", async () => {
    get.mockResolvedValue({ charges: [CHARGE] });
    send.mockResolvedValue({ ok: true });
    const ui = userEvent.setup();
    mount(<ReviewChargesPage />);
    await ui.click(await screen.findByRole("button", { name: "اعمال نشده (برگشت به کیف پول نماینده)" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("POST", "/api/panel/reseller-charges/7/resolve", { applied: false }));
  });

  it("refreshes the list when someone else already decided the charge (409)", async () => {
    get.mockResolvedValueOnce({ charges: [CHARGE] }).mockResolvedValue({ charges: [] });
    send.mockRejectedValue(refused(409, "این هزینه منتظر تصمیم نیست"));
    const ui = userEvent.setup();
    mount(<ReviewChargesPage />);
    await ui.click(await screen.findByRole("button", { name: "سرویس در پنل اعمال شده (قطعی شود)" }));
    expect(await screen.findByText("هزینه‌ای منتظر تصمیم نیست")).toBeTruthy();
  });
});

describe("a shop's terms on its edit page", () => {
  const TERMS: ShopTerms = {
    reseller_id: 30,
    discount_mode: "level",
    discount_percent: 0,
    plan_scope: "all",
    selected_plan_ids: [],
    plans: [
      { id: 1, name: "ماهانه", price: 100_000, is_trial: false, selected: false },
      { id: 2, name: "آزمایشی", price: 0, is_trial: true, selected: false },
    ],
    standing: STANDING,
  };

  it("opens the detail from the «تخفیف و پلن‌ها» row", async () => {
    const open = vi.fn();
    const ui = userEvent.setup();
    mount(<ShopTermsEntry onOpen={open} />);
    await ui.click(screen.getByRole("button", { name: /تخفیف و پلن‌ها/ }));
    expect(open).toHaveBeenCalledTimes(1);
  });

  it("shows this month's standing read-only: purchases, percent, level and what is left to the next level", async () => {
    get.mockResolvedValue(TERMS);
    mount(<ShopTermsDetail shopId={30} onBack={() => undefined} />);
    await screen.findByText("وضعیت این ماه");
    expect(get).toHaveBeenCalledWith("/api/panel/resellers/30/terms");
    expect(screen.getByText("۸۰۰٬۰۰۰ تومان")).toBeTruthy();
    expect(screen.getByText("۱۰٪")).toBeTruthy();
    expect(screen.getAllByText("نقره‌ای").length).toBeGreaterThan(0);
    expect(screen.getByText("۲۰۰٬۰۰۰ تومان")).toBeTruthy();
  });

  it("shows the percent field only in fixed mode and the plan list only for a selection, labelling trial plans", async () => {
    get.mockResolvedValue(TERMS);
    const ui = userEvent.setup();
    mount(<ShopTermsDetail shopId={30} onBack={() => undefined} />);
    await screen.findByText("وضعیت این ماه");
    expect(screen.queryByRole("textbox", { name: /درصد تخفیف/ })).toBeNull();
    expect(screen.queryByRole("checkbox")).toBeNull();

    await ui.click(screen.getByRole("button", { name: /نوع تخفیف/ }));
    await ui.click(await screen.findByRole("option", { name: /درصد ثابت/ }));
    expect(await screen.findByRole("textbox", { name: /درصد تخفیف/ })).toBeTruthy();

    await ui.click(screen.getByRole("button", { name: /پلن‌های قابل فروش/ }));
    await ui.click(await screen.findByRole("option", { name: /پلن‌های انتخاب‌شده/ }));
    expect(await screen.findByRole("checkbox", { name: /آزمایشی — ۰ تومان \(آزمایشی\)/ })).toBeTruthy();
  });

  it("saves the fixed percent and the selected plans with PUT", async () => {
    get.mockResolvedValue({ ...TERMS, discount_mode: "fixed", discount_percent: 15, plan_scope: "selected", selected_plan_ids: [1] });
    send.mockResolvedValue(TERMS);
    const ui = userEvent.setup();
    mount(<ShopTermsDetail shopId={30} onBack={() => undefined} />);
    await ui.click(await screen.findByRole("checkbox", { name: /ماهانه/ }));
    await ui.click(screen.getByRole("checkbox", { name: /آزمایشی/ }));
    const percent = screen.getByRole("textbox", { name: /درصد تخفیف/ });
    await ui.clear(percent);
    await ui.type(percent, "20");
    await ui.click(screen.getByRole("button", { name: "ذخیرهٔ شرایط" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("PUT", "/api/panel/resellers/30/terms", { discount_mode: "fixed", discount_percent: 20, plan_scope: "selected", selected_plan_ids: [2] }));
  });

  it("will not save an out-of-range percent or an empty selection", async () => {
    get.mockResolvedValue({ ...TERMS, discount_mode: "fixed", discount_percent: 15, plan_scope: "selected", selected_plan_ids: [1] });
    const ui = userEvent.setup();
    mount(<ShopTermsDetail shopId={30} onBack={() => undefined} />);
    const percent = await screen.findByRole("textbox", { name: /درصد تخفیف/ });
    await ui.clear(percent);
    await ui.type(percent, "101");
    const save = screen.getByRole("button", { name: "ذخیرهٔ شرایط" });
    expect(save.hasAttribute("disabled") || save.getAttribute("aria-disabled") === "true").toBe(true);
    await ui.clear(percent);
    await ui.type(percent, "20");
    await ui.click(screen.getByRole("checkbox", { name: /ماهانه/ }));
    expect(screen.getByRole("button", { name: "ذخیرهٔ شرایط" }).hasAttribute("disabled") || screen.getByRole("button", { name: "ذخیرهٔ شرایط" }).getAttribute("aria-disabled") === "true").toBe(true);
    expect(send).not.toHaveBeenCalled();
  });

  it("shows the server's validation message from `detail`", async () => {
    get.mockResolvedValue(TERMS);
    send.mockRejectedValue(refused(400, "فقط پلن‌های فروش مالک قابل انتخاب‌اند"));
    const ui = userEvent.setup();
    mount(<ShopTermsDetail shopId={30} onBack={() => undefined} />);
    await screen.findByText("وضعیت این ماه");
    await ui.click(screen.getByRole("button", { name: "ذخیرهٔ شرایط" }));
    expect(await screen.findByText("فقط پلن‌های فروش مالک قابل انتخاب‌اند")).toBeTruthy();
  });

  it("goes back to the edit page", async () => {
    get.mockResolvedValue(TERMS);
    const back = vi.fn();
    const ui = userEvent.setup();
    mount(<ShopTermsDetail shopId={30} onBack={back} />);
    await ui.click(await screen.findByRole("button", { name: "بازگشت" }));
    expect(back).toHaveBeenCalled();
  });
});

describe("the shop edit page", () => {
  it("opens the terms detail at ?section=terms and goes back to the edit page without it", async () => {
    window.history.replaceState(null, "", "/resellers/30/edit?section=terms");
    get.mockImplementation((path: string) =>
      path === "/api/panel/resellers/30/terms"
        ? Promise.resolve({ reseller_id: 30, discount_mode: "level", discount_percent: 0, plan_scope: "all", selected_plan_ids: [], plans: [], standing: STANDING })
        : Promise.reject(new Error("اتصال برقرار نشد")),
    );
    const ui = userEvent.setup();
    mount(<ResellerEditPage />);
    expect(await screen.findByText("وضعیت این ماه")).toBeTruthy();
    await ui.click(screen.getByRole("button", { name: "بازگشت" }));
    await waitFor(() => expect(window.location.search).toBe(""));
    expect(get).toHaveBeenCalledWith("/api/panel/resellers/30/edit");
  });
});
