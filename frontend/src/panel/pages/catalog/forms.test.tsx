import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { panelAction } from "../../core/api";
import { TrialForm, WholesaleForm } from "./PlanForms";
import type { PlansOverview } from "./types";

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelAction: vi.fn(async () => ({ ok: true, message: "ذخیره شد" })) };
});

afterEach(() => {
  cleanup();
  vi.mocked(panelAction).mockClear();
});

describe("trial form", () => {
  const data = {
    trial: {
      exists: true,
      enabled: true,
      button_placement: "offer",
      placement_choices: [
        { value: "offer", label: "پیام ورودی" },
        { value: "keyboard", label: "کیبورد اصلی" },
        { value: "both", label: "هر دو" },
      ],
      for_service_owners: false,
      name: "تست",
      duration_days: 1,
      data_limit_gb: 1,
      pg_template_id: null,
      pg_group_ids: ["1"],
      naming: { prefix: "", suffix: "", pattern: "" },
      button_style: "inherit",
      limit_issue: null,
    },
    limits: {},
    groups: [{ id: 1, name: "g" }],
    templates: [],
    naming_defaults: { prefix: "", suffix: "", pattern: "" },
    plan_style_options: [],
  } as unknown as PlansOverview;

  it("sends where «دریافت تست» shows and whether service owners see it", async () => {
    const user = userEvent.setup();
    render(<TrialForm data={data} onDone={() => undefined} onCancel={() => undefined} />);
    expect(screen.getByText("محل دکمهٔ «دریافت تست»")).toBeTruthy();
    await user.click(screen.getByRole("switch", { name: /نمایش تست به مشتریانی که سرویس دارند/ }));
    await user.click(screen.getByRole("button", { name: "ذخیره پلن تست" }));
    await waitFor(() => expect(panelAction).toHaveBeenCalledTimes(1));
    const [path, fields] = vi.mocked(panelAction).mock.calls[0] as [string, Record<string, unknown>];
    expect(path).toBe("/plans/trial");
    expect(fields).toMatchObject({ trial_button_placement: "offer", trial_for_service_owners: true, trial_show_claimed: true });
  });
});

describe("wholesale form", () => {
  it("posts the tiers as the JSON the handler stores", async () => {
    const user = userEvent.setup();
    const data = {
      wholesale: { enabled: true, min_qty: "5", max_qty: "20", button_text: "📦 فروش عمده", tiers: [{ min: 20, percent: 20 }, { min: 5, percent: 10 }] },
    } as unknown as PlansOverview;
    render(<WholesaleForm data={data} onDone={() => undefined} onCancel={() => undefined} />);
    await user.click(screen.getByRole("button", { name: "ذخیره فروش عمده" }));
    await waitFor(() => expect(panelAction).toHaveBeenCalledTimes(1));
    const [path, fields] = vi.mocked(panelAction).mock.calls[0] as [string, Record<string, unknown>];
    expect(path).toBe("/plans/wholesale");
    expect(fields).toMatchObject({ wholesale_enabled: true, wholesale_min_qty: "5", wholesale_max_qty: "20", btn_wholesale: "📦 فروش عمده" });
    expect(JSON.parse(String(fields.wholesale_tiers))).toEqual([{ min: 5, percent: 10 }, { min: 20, percent: 20 }]);
  });
});
