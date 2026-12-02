import { toast } from "@heroui/react";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppToastProvider } from "@/components/feedback/AppToast";

const get = vi.fn();
const action = vi.fn();
const ask = vi.fn();

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelGet: (path: string) => get(path), panelAction: (path: string, fields: unknown) => action(path, fields) };
});
vi.mock("../../core/confirm", () => ({ confirm: (message: string, options: unknown) => ask(message, options) }));
vi.mock("../../layout/PanelShell", () => ({ PanelShell: ({ children }: { children: React.ReactNode }) => <>{children}</> }));

import { couponResultsLabel } from "./CouponPrograms";
import { budgetShare } from "./DiscountBudget";
import {
  audienceDetail,
  draftFromRule,
  draftProblem,
  emptyDraft,
  programFields,
  reductionLabel,
  resultsLabel,
  ruleFields,
  ruleStatus,
  ruleSummary,
  usesLabel,
} from "./discountRuleFields";
import type { CouponProgramRow, DiscountRuleRow, DiscountRulesData } from "./discountRulesTypes";
import { DiscountRulesPage } from "./DiscountRulesPage";

const EVENTS = [
  { id: "new", label: "خرید سرویس" },
  { id: "renew", label: "تمدید" },
  { id: "addon", label: "افزایش حجم یا زمان" },
];
const AUDIENCES = [
  { id: "all", label: "همهٔ مشتریان" },
  { id: "first", label: "اولین خرید" },
  { id: "repeat", label: "مشتری قبلی" },
  { id: "returning", label: "مشتری برگشتی" },
  { id: "early_renewal", label: "تمدید زودهنگام" },
];
const PLANS = [
  { id: 3, label: "پلن طلایی", is_active: true },
  { id: 5, label: "پلن قدیمی", is_active: false },
];

const RULE: DiscountRuleRow = {
  id: 7, name: "تخفیف تمدید", enabled: true, audience: "early_renewal", min_purchases: 0, audience_days: 7, events: ["renew"], plan_ids: [3],
  mode: "percent", percent: "12.5", fixed_amount: 0, max_per_order: 50000, min_order_amount: 20000, customer_max_count: null, max_uses: 10, used_count: 3,
  remaining_days: 12, is_expired: false, priority: 4, results: { orders: 5, discount: 120000, sales: 900000 },
};

function program(patch: Partial<CouponProgramRow>): CouponProgramRow {
  return {
    trigger: "next_purchase", label: "کوپن خرید بعدی", enabled: true, has_monthly_cap: false, has_inactive_days: false, percent: 10, max_discount: null,
    min_purchase: 0, valid_days: 14, monthly_cap: null, inactive_days: 30, results: { issued: 12, used: 4 }, ...patch,
  };
}

const PROGRAMS: CouponProgramRow[] = [
  program({}),
  program({ trigger: "referral_welcome", label: "کوپن خوش‌آمد دعوت", enabled: false }),
  program({ trigger: "referral_reward", label: "کوپن پاداش دعوت", has_monthly_cap: true, monthly_cap: 20 }),
  program({ trigger: "win_back", label: "کوپن بازگشت مشتری", has_inactive_days: true, inactive_days: 45 }),
];

function data(patch: Partial<DiscountRulesData> = {}): DiscountRulesData {
  return {
    sections: [], rules: [RULE], plans: PLANS, audiences: AUDIENCES, events: EVENTS, max_percent: 90, programs: PROGRAMS, max_coupon_percent: 90,
    max_coupon_days: 365, budget: { monthly: 1000000, used: 250000 }, report_days: 30, ...patch,
  };
}

beforeEach(() => {
  get.mockReset();
  action.mockReset();
  ask.mockReset();
  ask.mockResolvedValue(true);
  action.mockResolvedValue({ ok: true, message: "" });
});

afterEach(() => {
  cleanup();
  toast.clear();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function mount() {
  return render(
    <>
      <AppToastProvider />
      <DiscountRulesPage />
    </>,
  );
}

describe("rule labels", () => {
  it("shows a percent or a fixed amount with the per-order cap", () => {
    expect(reductionLabel({ mode: "percent", percent: "15", fixed_amount: 0, max_per_order: null })).toBe("۱۵٪");
    expect(reductionLabel({ mode: "percent", percent: "12.5", fixed_amount: 0, max_per_order: 50000 })).toBe("۱۲٫۵٪ · سقف ۵۰٬۰۰۰ تومان");
    expect(reductionLabel({ mode: "fixed", percent: "0", fixed_amount: 20000, max_per_order: null })).toBe("۲۰٬۰۰۰ تومان");
  });

  it("shows the number each audience carries", () => {
    expect(audienceDetail({ audience: "repeat", min_purchases: 2, audience_days: 0 })).toBe("حداقل ۲ خرید قبلی");
    expect(audienceDetail({ audience: "returning", min_purchases: 0, audience_days: 30 })).toBe("بعد از ۳۰ روز بدون خرید");
    expect(audienceDetail({ audience: "early_renewal", min_purchases: 0, audience_days: 7 })).toBe("تا ۷ روز مانده به پایان");
    expect(audienceDetail({ audience: "all", min_purchases: 0, audience_days: 0 })).toBe("");
  });

  it("shows uses with and without a limit", () => {
    expect(usesLabel({ used_count: 3, max_uses: 10 })).toBe("۳ از ۱۰");
    expect(usesLabel({ used_count: 3, max_uses: null })).toBe("۳");
  });

  it("shows the delivered orders and what they were given, or a dash", () => {
    expect(resultsLabel({ orders: 5, discount: 120000, sales: 900000 })).toBe("۵ سفارش · ۱۲۰٬۰۰۰ تومان تخفیف");
    expect(resultsLabel({ orders: 0, discount: 0, sales: 0 })).toBe("—");
  });

  it("lets an expired rule read as ended whatever its switch says", () => {
    expect(ruleStatus({ enabled: true, is_expired: true }).label).toBe("پایان‌یافته");
    expect(ruleStatus({ enabled: true, is_expired: false }).label).toBe("فعال");
    expect(ruleStatus({ enabled: false, is_expired: false }).label).toBe("متوقف");
  });

  it("sums a rule up in one line", () => {
    expect(ruleSummary(RULE, EVENTS, PLANS)).toBe("تمدید · پلن طلایی · حداقل خرید ۲۰٬۰۰۰ تومان · ۱۲ روز تا پایان");
    expect(ruleSummary({ ...RULE, events: ["new", "renew"], plan_ids: [], min_order_amount: 0, remaining_days: null }, EVENTS, PLANS)).toBe("خرید سرویس، تمدید · همهٔ پلن‌ها");
  });

  it("labels coupon results and the budget share", () => {
    expect(couponResultsLabel({ issued: 12, used: 4 }, 30)).toBe("۱۲ صادر شده · ۴ استفاده‌شده در ۳۰ روز اخیر");
    expect(budgetShare({ monthly: 1000000, used: 250000 })).toBe("۲۵٪ از سقف");
    expect(budgetShare({ monthly: 1000, used: 5000 })).toBe("۱۰۰٪ از سقف");
    expect(budgetShare({ monthly: 0, used: 5000 })).toBeNull();
  });
});

describe("rule form fields", () => {
  const base = { ...emptyDraft(["new", "renew", "addon"]), name: " عید ", percent: "15" };

  it("sends the checked events as flags and leaves empty optional fields out", () => {
    const fields = ruleFields({ ...base, events: ["new", "addon"] });
    expect(fields).toMatchObject({ name: "عید", audience: "all", mode: "percent", percent: "15", event_new: "1", event_addon: "1", min_order_amount: "0", priority: "0" });
    expect(fields.event_renew).toBeUndefined();
    for (const key of ["max_per_order", "customer_max_count", "max_uses", "valid_days", "fixed_amount"]) expect(fields[key]).toBeUndefined();
  });

  it("sends a fixed amount without a percent", () => {
    const fields = ruleFields({ ...base, mode: "fixed", fixedAmount: "20000", percent: "15" });
    expect(fields).toMatchObject({ mode: "fixed", fixed_amount: "20000" });
    expect(fields.percent).toBeUndefined();
  });

  it("sends the chosen plans as a list and the day or purchase count only for the audience that has it", () => {
    expect(ruleFields({ ...base, planIds: ["3", "5"] }).plan_ids).toEqual(["3", "5"]);
    expect(ruleFields({ ...base, audience: "repeat", minPurchases: "2", audienceDays: "9" })).toMatchObject({ min_purchases: "2", audience_days: "0" });
    expect(ruleFields({ ...base, audience: "returning", minPurchases: "2", audienceDays: "9" })).toMatchObject({ min_purchases: "0", audience_days: "9" });
    expect(ruleFields({ ...base, audience: "early_renewal", audienceDays: "7" })).toMatchObject({ min_purchases: "0", audience_days: "7" });
    expect(ruleFields(base)).toMatchObject({ min_purchases: "0", audience_days: "0" });
  });

  it("starts an edit from the days that are left", () => {
    const draft = draftFromRule(RULE);
    expect(draft).toMatchObject({ validDays: "12", planIds: ["3"], percent: "12.5", maxPerOrder: "50000", customerMaxCount: "", maxUses: "10", fixedAmount: "" });
    expect(draftFromRule({ ...RULE, remaining_days: null }).validDays).toBe("");
    expect(draftFromRule({ ...RULE, mode: "fixed", fixed_amount: 9000, percent: "0" })).toMatchObject({ fixedAmount: "9000", percent: "" });
  });

  it("stops a rule with no name or no purchase type", () => {
    expect(draftProblem({ ...base, name: "  " })).toBeTruthy();
    expect(draftProblem({ ...base, events: [] })).toBeTruthy();
    expect(draftProblem(base)).toBeNull();
  });

  it("sends each program only the extra field it has", () => {
    const welcome = programFields(PROGRAMS[0]!, { enabled: false, percent: "10", maxDiscount: "", minPurchase: "", validDays: "14", monthlyCap: "5", inactiveDays: "9" });
    expect(welcome).toMatchObject({ percent: "10", valid_days: "14", min_purchase: "0" });
    for (const key of ["enabled", "max_discount", "monthly_cap", "inactive_days"]) expect(welcome[key]).toBeUndefined();
    const reward = programFields(PROGRAMS[2]!, { enabled: true, percent: "10", maxDiscount: "5000", minPurchase: "0", validDays: "14", monthlyCap: "20", inactiveDays: "9" });
    expect(reward).toMatchObject({ enabled: "1", max_discount: "5000", monthly_cap: "20" });
    expect(reward.inactive_days).toBeUndefined();
    const winBack = programFields(PROGRAMS[3]!, { enabled: true, percent: "10", maxDiscount: "", minPurchase: "0", validDays: "14", monthlyCap: "20", inactiveDays: "45" });
    expect(winBack).toMatchObject({ inactive_days: "45" });
    expect(winBack.monthly_cap).toBeUndefined();
  });
});

describe("plan_ids on the wire", () => {
  it("posts one plan_ids entry per chosen plan", async () => {
    const real = await vi.importActual<typeof import("../../core/api")>("../../core/api");
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: true, message: "" }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await real.panelAction("/discount-rules/rules", ruleFields({ ...emptyDraft(["new"]), name: "الف", percent: "5", planIds: ["3", "5"] }));
    const body = (fetchMock.mock.calls[0]![1] as { body: FormData }).body;
    expect(body.getAll("plan_ids")).toEqual(["3", "5"]);
    expect(body.has("event_renew")).toBe(false);
    expect(body.get("event_new")).toBe("1");
  });
});

describe("discount rules page", () => {
  it("lists a rule with its figures", async () => {
    get.mockResolvedValue(data());
    mount();
    expect(await screen.findByText("تخفیف تمدید")).toBeTruthy();
    expect(get).toHaveBeenCalledWith("/api/panel/discount-rules");
    expect(screen.getByText("۱۲٫۵٪ · سقف ۵۰٬۰۰۰ تومان")).toBeTruthy();
    expect(screen.getByText("۳ از ۱۰")).toBeTruthy();
    expect(screen.getByText("۵ سفارش · ۱۲۰٬۰۰۰ تومان تخفیف")).toBeTruthy();
    expect(screen.getByText("تمدید زودهنگام")).toBeTruthy();
    expect(screen.getByText("فعال")).toBeTruthy();
  });

  it("says so when there is no rule", async () => {
    get.mockResolvedValue(data({ rules: [] }));
    mount();
    expect(await screen.findByText("هنوز قانونی تعریف نشده است.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "قانون تازه" })).toBeTruthy();
  });

  it("shows a failed load as an error and not a blank page", async () => {
    get.mockRejectedValue(new Error("down"));
    mount();
    expect(await screen.findByRole("button", { name: /تلاش دوباره/ })).toBeTruthy();
  });

  it("creates a rule from the form", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(data({ rules: [] }));
    mount();
    await user.click(await screen.findByRole("button", { name: "قانون تازه" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByRole("textbox", { name: /^نام قانون/ }), "عید");
    await user.type(within(dialog).getByRole("textbox", { name: /^درصد تخفیف/ }), "12.5");
    await user.click(within(dialog).getByRole("checkbox", { name: "تمدید" }));
    await user.click(within(dialog).getByRole("checkbox", { name: "پلن طلایی" }));
    await user.click(within(dialog).getByRole("button", { name: "ساخت قانون" }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    const [path, fields] = action.mock.calls[0] as [string, Record<string, unknown>];
    expect(path).toBe("/discount-rules/rules");
    expect(fields).toMatchObject({ name: "عید", audience: "all", mode: "percent", percent: "12.5", event_new: "1", event_addon: "1", plan_ids: ["3"], min_order_amount: "0" });
    expect(fields.event_renew).toBeUndefined();
    expect(fields.valid_days).toBeUndefined();
  });

  it("does not post a rule with no purchase type", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(data({ rules: [] }));
    mount();
    await user.click(await screen.findByRole("button", { name: "قانون تازه" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByRole("textbox", { name: /^نام قانون/ }), "عید");
    await user.type(within(dialog).getByRole("textbox", { name: /^درصد تخفیف/ }), "5");
    for (const name of ["خرید سرویس", "تمدید", "افزایش حجم یا زمان"]) await user.click(within(dialog).getByRole("checkbox", { name }));
    await user.click(within(dialog).getByRole("button", { name: "ساخت قانون" }));
    expect(await within(dialog).findByRole("alert")).toBeTruthy();
    expect(action).not.toHaveBeenCalled();
  });

  it("edits a rule, starting from the saved values", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(data());
    mount();
    await user.click(await screen.findByRole("button", { name: "عملیات تخفیف تمدید" }));
    await user.click(await screen.findByRole("menuitem", { name: /ویرایش/ }));
    const dialog = await screen.findByRole("dialog");
    expect((within(dialog).getByRole("textbox", { name: /^نام قانون/ }) as HTMLInputElement).value).toBe("تخفیف تمدید");
    expect((within(dialog).getByRole("textbox", { name: /^مدت اعتبار/ }) as HTMLInputElement).value).toBe("۱۲");
    await user.click(within(dialog).getByRole("button", { name: "ذخیرهٔ قانون" }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    const [path, fields] = action.mock.calls[0] as [string, Record<string, unknown>];
    expect(path).toBe("/discount-rules/rules/7");
    expect(fields).toMatchObject({ name: "تخفیف تمدید", audience: "early_renewal", audience_days: "7", event_renew: "1", plan_ids: ["3"], percent: "12.5", valid_days: "12", max_uses: "10" });
  });

  it("turns a rule off, and on again with the flag", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(data({ rules: [RULE, { ...RULE, id: 8, name: "قانون خاموش", enabled: false }] }));
    mount();
    await user.click(await screen.findByRole("button", { name: "عملیات تخفیف تمدید" }));
    await user.click(await screen.findByRole("menuitem", { name: /غیرفعال کردن/ }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/discount-rules/rules/7/toggle", { enabled: false }));
    await user.click(await screen.findByRole("button", { name: "عملیات قانون خاموش" }));
    await user.click(await screen.findByRole("menuitem", { name: /فعال کردن/ }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/discount-rules/rules/8/toggle", { enabled: true }));
  });

  it("asks before deleting a rule and says past orders keep their price", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(data());
    mount();
    await user.click(await screen.findByRole("button", { name: "عملیات تخفیف تمدید" }));
    await user.click(await screen.findByRole("menuitem", { name: /حذف/ }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/discount-rules/rules/7/delete", {}));
    const [, options] = ask.mock.calls[0] as [string, { description: string }];
    expect(options.description).toContain("سفارش‌های قبلی همان قیمت قبلی را نگه می‌دارند");
  });

  it("does not delete when the answer is no", async () => {
    const user = userEvent.setup();
    ask.mockResolvedValue(false);
    get.mockResolvedValue(data());
    mount();
    await user.click(await screen.findByRole("button", { name: "عملیات تخفیف تمدید" }));
    await user.click(await screen.findByRole("menuitem", { name: /حذف/ }));
    await waitFor(() => expect(ask).toHaveBeenCalled());
    expect(action).not.toHaveBeenCalled();
  });

  it("saves one coupon program with only its own extra field", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(data());
    mount();
    const form = await screen.findByRole("form", { name: "کوپن بازگشت مشتری" });
    expect(within(form).getByText("۱۲ صادر شده · ۴ استفاده‌شده در ۳۰ روز اخیر")).toBeTruthy();
    await user.click(within(form).getByRole("button", { name: "ذخیرهٔ کوپن بازگشت مشتری" }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    const [path, fields] = action.mock.calls[0] as [string, Record<string, unknown>];
    expect(path).toBe("/discount-rules/coupons/win_back");
    expect(fields).toMatchObject({ enabled: "1", percent: "10", valid_days: "14", min_purchase: "0", inactive_days: "45" });
    expect(fields.monthly_cap).toBeUndefined();
    expect(fields.max_discount).toBeUndefined();
  });

  it("gives only the referral reward a monthly cap", async () => {
    get.mockResolvedValue(data());
    mount();
    expect(within(await screen.findByRole("form", { name: "کوپن پاداش دعوت" })).getByRole("textbox", { name: /^سقف ماهانه/ })).toBeTruthy();
    expect(within(screen.getByRole("form", { name: "کوپن خرید بعدی" })).queryByRole("textbox", { name: /^سقف ماهانه/ })).toBeNull();
  });

  it("shows the month's budget and saves a new one", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(data());
    mount();
    expect(await screen.findByText("۲۵٪ از سقف")).toBeTruthy();
    const field = screen.getByRole("textbox", { name: /^سقف ماهانه \(تومان\)/ });
    await user.clear(field);
    await user.type(field, "0");
    await user.click(screen.getByRole("button", { name: "ذخیرهٔ بودجه" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/discount-rules/budget", { monthly_budget: "0" }));
  });

  it("shows a hostile name as text", async () => {
    get.mockResolvedValue(data({ rules: [{ ...RULE, name: "<img src=x onerror=alert(1)>" }] }));
    const { container } = mount();
    expect(await screen.findByText("<img src=x onerror=alert(1)>")).toBeTruthy();
    expect(container.querySelector("img")).toBeNull();
  });
});
