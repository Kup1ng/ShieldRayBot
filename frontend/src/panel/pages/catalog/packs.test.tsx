import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { panelAction } from "../../core/api";
import { AddonPackCreateForm } from "./AddonPackCreateForm";
import { FixedPlanForm, PlanEditForm } from "./PlanForms";
import type { PlanEdit, PlansOverview, StyleOption, UserPackConfig } from "./types";

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelAction: vi.fn(async () => ({ ok: true, message: "ذخیره شد" })) };
});

const LIMITS = { cards: [], per_user_data_max_text: null, per_user_expire_max_days: null, account_data_limit_text: null, max_users: null };
const STYLES: StyleOption[] = [
  { value: "inherit", label: "ارث از پیش‌فرض", tone: "default" },
  { value: "", label: "سفید", tone: "default" },
  { value: "primary", label: "آبی", tone: "primary" },
  { value: "success", label: "سبز", tone: "success" },
  { value: "danger", label: "قرمز", tone: "danger" },
];
const USER_CONFIG: UserPackConfig = { max_per_kind: 20, batch: { max_rows: 3, max_volume_gb: 10000, max_days: 3650 }, volume: { defaults: [1, 5, 10, 50], max: 10000 }, duration: { defaults: [1, 3, 6, 12], max: 120 } };

async function posted(): Promise<{ path: string; fields: Record<string, unknown> }> {
  await waitFor(() => expect(panelAction).toHaveBeenCalledTimes(1));
  const [path, fields] = vi.mocked(panelAction).mock.calls[0] as [string, Record<string, unknown>];
  return { path, fields };
}

afterEach(() => {
  cleanup();
  vi.mocked(panelAction).mockClear();
});

const USER_PLAN: PlanEdit["plan"] = {
  id: 4, name: "ویژه", price: 1000, duration_days: 30, data_limit_gb: null, description: "", category_id: null, sort_order: 0, pg_template_id: null,
  pg_group_ids: ["2"], naming: { prefix: "", suffix: "", pattern: "" }, button_style: "inherit", is_trial: false, carry_remaining_volume: false, carry_remaining_time: true,
  allow_buy_extra: true, extra_gb_price: 700, extra_month_price: 9000,
};

function userEdit(plan: Partial<PlanEdit["plan"]> = {}, packs: PlanEdit["packs"] = { volume: [{ amount: 5, button_style: "inherit" }, { amount: 20, button_style: "danger" }], duration: [{ amount: 3, button_style: "" }] }): PlanEdit {
  return {
    plan: { ...USER_PLAN, ...plan },
    packs,
    pack_style_options: STYLES,
    pack_config: { user: USER_CONFIG },
    pg_error: null,
    limits: LIMITS,
    templates: [],
    groups: [{ id: 2, name: "گروه" }],
    categories: [],
    category_style_options: STYLES,
    naming_defaults: { prefix: "clk", suffix: "", pattern: "{prefix}_{random}{suffix}" },
    plan_style_options: STYLES.slice(0, 2),
  };
}

describe("customer plan add-on packs", () => {
  it("posts the plan's own volume and month stairs under the names the handler pairs by row", async () => {
    const user = userEvent.setup();
    render(<PlanEditForm data={userEdit()} onDone={() => undefined} onCancel={() => undefined} />);
    await user.click(screen.getByRole("button", { name: "ذخیره تغییرات" }));
    const { path, fields } = await posted();
    expect(path).toBe("/plans/4/edit");
    expect(fields).toMatchObject({
      allow_buy_extra: true,
      extra_gb_price: "700",
      extra_month_price: "9000",
      plan_vol_amount: ["5", "20"],
      plan_vol_style: ["inherit", "danger"],
      plan_dur_amount: ["3"],
      plan_dur_style: [""],
    });
  });

  it("prices a month line with the monthly rate and edits it", async () => {
    const user = userEvent.setup();
    render(<PlanEditForm data={userEdit()} onDone={() => undefined} onCancel={() => undefined} />);
    await user.click(screen.getByRole("tab", { name: /زمان/ }));
    // 3 months × 9,000 toman.
    expect(screen.getByText(/۲۷٬۰۰۰ تومان/)).toBeTruthy();
    const months = screen.getByRole("textbox", { name: "مقدار ماه بسته" });
    await user.clear(months);
    await user.type(months, "6");
    expect(screen.getByText(/۵۴٬۰۰۰ تومان/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "ذخیره تغییرات" }));
    const { fields } = await posted();
    expect(fields.plan_dur_amount).toEqual(["6"]);
  });

  it("sends only the off switch when extra sales are off, so the handler clears the plan's packs", async () => {
    const user = userEvent.setup();
    render(<PlanEditForm data={userEdit()} onDone={() => undefined} onCancel={() => undefined} />);
    await user.click(screen.getByRole("switch", { name: /کاربر بتواند حجم و زمان اضافه بخرد/ }));
    await user.click(screen.getByRole("button", { name: "ذخیره تغییرات" }));
    const { fields } = await posted();
    expect(fields.allow_buy_extra).toBe(false);
    for (const key of ["extra_gb_price", "extra_month_price", "plan_vol_amount", "plan_dur_amount"]) expect(fields).not.toHaveProperty(key);
  });

  it("posts the volume and time carry switches with their stored values", async () => {
    const user = userEvent.setup();
    render(<PlanEditForm data={userEdit()} onDone={() => undefined} onCancel={() => undefined} />);
    await user.click(screen.getByRole("button", { name: "ذخیره تغییرات" }));
    const { fields } = await posted();
    expect([fields.carry_remaining_volume, fields.carry_remaining_time]).toEqual([false, true]);
  });

  it("starts a new plan with the default stairs once extra sales are switched on", async () => {
    const user = userEvent.setup();
    const data = {
      categories: [], groups: [{ id: 2, name: "گروه" }], templates: [], can_create_template: false, limits: LIMITS, is_platform_admin: false,
      naming_defaults: { prefix: "clk", suffix: "", pattern: "{prefix}_{random}{suffix}" }, plan_style_options: STYLES.slice(0, 2),
      pack_style_options: STYLES, pack_config: { user: USER_CONFIG },
    } as unknown as PlansOverview;
    render(<FixedPlanForm data={data} onDone={() => undefined} onCancel={() => undefined} />);
    expect(screen.queryByRole("tab", { name: /زمان/ })).toBeNull();
    await user.click(screen.getByRole("switch", { name: /کاربر بتواند حجم و زمان اضافه بخرد/ }));
    const panel = screen.getByRole("tabpanel");
    expect(within(panel).getAllByRole("textbox", { name: "مقدار حجم بسته" })).toHaveLength(4);
    await user.type(screen.getByRole("textbox", { name: /^نام پلن/ }), "جدید");
    await user.type(screen.getByRole("textbox", { name: /^قیمت \(تومان\)/ }), "1000");
    await user.click(screen.getByRole("button", { name: "ذخیره پلن" }));
    const { path, fields } = await posted();
    expect(path).toBe("/plans");
    expect(fields).toMatchObject({ carry_remaining_volume: true, carry_remaining_time: true, allow_buy_extra: true, extra_gb_price: "0", extra_month_price: "0" });
    expect(fields.plan_vol_amount).toEqual(["1", "5", "10", "50"]);
    expect(fields.plan_dur_amount).toEqual(["1", "3", "6", "12"]);
    expect(fields.plan_dur_style).toEqual(["inherit", "inherit", "inherit", "inherit"]);
  });
});

describe("pack editor lines", () => {
  it("adds, edits and removes a line and shows the computed price of each", async () => {
    const user = userEvent.setup();
    render(<PlanEditForm data={userEdit()} onDone={() => undefined} onCancel={() => undefined} />);
    const volumeRows = () => screen.getAllByRole("textbox", { name: "مقدار حجم بسته" });
    expect(volumeRows()).toHaveLength(2);
    // 20 GB × 700 toman, grouped with Persian digits.
    expect(screen.getByText(/۱۴٬۰۰۰ تومان/)).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "افزودن بستهٔ حجم" }));
    expect(volumeRows()).toHaveLength(3);
    await user.clear(volumeRows()[2]);
    await user.type(volumeRows()[2], "7");
    await user.click(screen.getAllByRole("button", { name: "حذف بسته حجم" })[0]);
    expect(volumeRows()).toHaveLength(2);

    await user.click(screen.getByRole("button", { name: "ذخیره تغییرات" }));
    const { fields } = await posted();
    expect(fields.plan_vol_amount).toEqual(["20", "7"]);
    expect(fields.plan_vol_style).toEqual(["danger", "inherit"]);
  });

  it("keeps the line limit and a colour a line was given", async () => {
    const user = userEvent.setup();
    const data = { ...userEdit({}, { volume: [{ amount: 1, button_style: "inherit" }, { amount: 2, button_style: "inherit" }, { amount: 3, button_style: "inherit" }], duration: [] }), pack_config: { user: { ...USER_CONFIG, max_per_kind: 3 } } };
    render(<PlanEditForm data={data} onDone={() => undefined} onCancel={() => undefined} />);
    expect(screen.getByRole("button", { name: "افزودن بستهٔ حجم" }).hasAttribute("disabled")).toBe(true);
    await user.click(screen.getAllByRole("button", { name: /رنگ دکمه بسته حجم/ })[0]);
    await user.click(await screen.findByRole("option", { name: "قرمز" }));
    await user.click(screen.getByRole("button", { name: "ذخیره تغییرات" }));
    const { fields } = await posted();
    expect(fields.plan_vol_style).toEqual(["danger", "inherit", "inherit"]);
  });
});

describe("general add-on pack create form", () => {
  const data = {
    plans: [{ id: 4, name: "ویژه" }],
    categories: [{ id: 3, name: "دسته", audience: "users", is_active: true }],
    pack_style_options: STYLES,
    pack_config: { user: USER_CONFIG },
  } as unknown as PlansOverview;

  it("posts one pack with the single-row field names", async () => {
    const user = userEvent.setup();
    render(<AddonPackCreateForm data={data} kind="volume" onDone={() => undefined} onCancel={() => undefined} />);
    await user.type(screen.getByRole("textbox", { name: /^نام بسته/ }), "ده گیگ");
    await user.type(screen.getByRole("textbox", { name: "مقدار بسته" }), "10");
    await user.type(screen.getByRole("textbox", { name: "قیمت بسته (تومان)" }), "50000");
    await user.click(screen.getByRole("button", { name: "افزودن بسته" }));
    const { path, fields } = await posted();
    expect(path).toBe("/plans/addons");
    expect(fields).toMatchObject({ kind: "volume", name: "ده گیگ", plan_id: "", category_id: "", sort_order: "0", amount: ["10"], price: ["50000"], button_style: ["inherit"] });
  });

  it("posts several rows with their colours and leaves the name to the handler", async () => {
    const user = userEvent.setup();
    render(<AddonPackCreateForm data={data} kind="duration" onDone={() => undefined} onCancel={() => undefined} />);
    await user.type(screen.getByRole("textbox", { name: /^نام بسته/ }), "نام");
    await user.type(screen.getByRole("textbox", { name: "مقدار بسته" }), "7");
    await user.type(screen.getByRole("textbox", { name: "قیمت بسته (تومان)" }), "1000");
    await user.click(screen.getByRole("button", { name: "افزودن ردیف" }));
    const amounts = screen.getAllByRole("textbox", { name: "مقدار بسته" });
    await user.type(amounts[1], "30");
    await user.type(screen.getAllByRole("textbox", { name: "قیمت بسته (تومان)" })[1], "4000");
    await user.click(screen.getAllByRole("button", { name: /رنگ دکمه بسته در ربات/ })[1]);
    await user.click(await screen.findByRole("option", { name: "سبز" }));
    await user.click(screen.getByRole("button", { name: "افزودن بسته‌ها" }));
    const { fields } = await posted();
    expect(fields).toMatchObject({ kind: "duration", name: "", amount: ["7", "30"], price: ["1000", "4000"], button_style: ["inherit", "success"] });
  });

  it("stops at the row limit and drops the category when the pack belongs to a plan", async () => {
    const user = userEvent.setup();
    render(<AddonPackCreateForm data={data} kind="volume" onDone={() => undefined} onCancel={() => undefined} />);
    for (let i = 0; i < 5; i += 1) if (!screen.getByRole("button", { name: "افزودن ردیف" }).hasAttribute("disabled")) await user.click(screen.getByRole("button", { name: "افزودن ردیف" }));
    expect(screen.getAllByRole("textbox", { name: "مقدار بسته" })).toHaveLength(3);
    expect(screen.getByRole("button", { name: "افزودن ردیف" }).hasAttribute("disabled")).toBe(true);
    await user.click(screen.getByRole("button", { name: /پلن اختصاصی/ }));
    await user.click(await screen.findByRole("option", { name: "ویژه" }));
    for (const input of screen.getAllByRole("textbox", { name: "مقدار بسته" })) await user.type(input, "1");
    for (const input of screen.getAllByRole("textbox", { name: "قیمت بسته (تومان)" })) await user.type(input, "5");
    await user.click(screen.getByRole("button", { name: "افزودن بسته‌ها" }));
    const { fields } = await posted();
    expect(fields).toMatchObject({ plan_id: "4", category_id: "" });
    expect(fields.amount).toEqual(["1", "1", "1"]);
  });
});
