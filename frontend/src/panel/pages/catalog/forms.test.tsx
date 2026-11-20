import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { panelAction } from "../../core/api";
import { WholesaleForm } from "./PlanForms";
import type { PlansOverview } from "./types";

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelAction: vi.fn(async () => ({ ok: true, message: "ذخیره شد" })) };
});

afterEach(() => {
  cleanup();
  vi.mocked(panelAction).mockClear();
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
