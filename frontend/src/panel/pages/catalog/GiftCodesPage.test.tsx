import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { GiftCodesPage } from "./GiftCodesPage";
import type { GiftCode, GiftCodesData } from "./types";

const get = vi.fn();
const action = vi.fn();

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelGet: (path: string) => get(path), panelAction: (path: string, fields: unknown) => action(path, fields) };
});
vi.mock("../../core/session", () => ({
  usePanelSession: () => ({ session: { nav: [{ id: "shop", items: [{ id: "gift_codes" }] }] }, refresh: vi.fn() }),
}));
vi.mock("../../layout/PanelShell", () => ({ PanelShell: ({ children }: { children: React.ReactNode }) => <>{children}</> }));

const CODE: GiftCode = {
  id: 9, code: "SPRING", kind: "discount", amount: 0, percent: 15, max_discount_toman: 40000, max_uses: 10, max_uses_per_user: null, used_count: 2,
  first_purchase_only: false, purchase_types: ["new"], purchase_label: "خرید جدید", note: "بهار", is_active: true, state: "فعال",
  expiry_days: "5", expiry_label: "2030/01/01 12:00", plans_label: "", plan_ids: [],
};

const DATA: GiftCodesData = {
  codes: [CODE],
  plans: [],
  purchase_types: [{ key: "new", label: "خرید جدید" }],
  limits: { max_amount: 50_000_000, max_uses: 1000, max_expiry_days: 3650, list_limit: 200 },
  tabs: [],
};

beforeEach(() => {
  get.mockReset();
  action.mockReset();
  get.mockResolvedValue(DATA);
  action.mockResolvedValue({ ok: true, message: "کد حذف شد: SPRING" });
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

async function chooseDelete(user: ReturnType<typeof userEvent.setup>) {
  render(<GiftCodesPage />);
  await user.click(await screen.findByRole("button", { name: "عملیات کد SPRING" }));
  await user.click(await screen.findByRole("menuitem", { name: /حذف/ }));
}

describe("gift codes page", () => {
  it("deletes a code only after the staff member confirms", async () => {
    const ask = vi.spyOn(window, "confirm").mockReturnValue(true);
    const user = userEvent.setup();
    await chooseDelete(user);
    await waitFor(() => expect(action).toHaveBeenCalledWith("/plans/gift-codes/9/delete", {}));
    expect(ask.mock.calls[0][0]).toContain("SPRING");
  });

  it("keeps the code when the staff member says no", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(false);
    const user = userEvent.setup();
    await chooseDelete(user);
    expect(action).not.toHaveBeenCalled();
  });
});
