import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();
const action = vi.fn();

vi.mock("../../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../../core/api")>();
  return { ...actual, panelGet: (path: string) => get(path), panelAction: (path: string, fields: unknown) => action(path, fields) };
});
vi.mock("../../../core/confirm", () => ({ confirm: vi.fn() }));
vi.mock("../../../core/session", () => ({
  usePanelSession: () => ({
    session: { csrf_token: "token", alerts: { tickets: 0, inbox: false, cancellations: false }, nav: [{ id: "shop", items: [{ id: "customers" }] }] },
    refresh: vi.fn(),
  }),
}));
vi.mock("../../../layout/PanelShell", () => ({ PanelShell: ({ children }: { children: React.ReactNode }) => <>{children}</> }));

import type { TicketsOverview } from "../types";
import { TicketsPage } from "./TicketsPage";

const SHOP_SAVE = "/shop-settings/miniapp-support";
const OVERVIEW: TicketsOverview = {
  is_owner: false,
  can_create: false,
  can_manage_supports: true,
  show_bot_tickets: false,
  support_button: { support_mode: "ticket", support_url: "", support_url_max: 300, save_action: SHOP_SAVE },
  panel_tickets: [],
  bot_tickets: [],
  priorities: [],
  limit: 150,
};

beforeEach(() => {
  get.mockReset();
  action.mockReset();
  action.mockResolvedValue({ ok: true, message: "ذخیره شد" });
  window.history.replaceState(null, "", "/tickets");
});
afterEach(cleanup);

describe("the support button card on the support page", () => {
  it("shows the two choices and saves the choice to the endpoint the server named", async () => {
    get.mockResolvedValue(OVERVIEW);
    render(<TicketsPage />);
    expect(await screen.findByText("دکمهٔ پشتیبانی")).toBeTruthy();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /«پشتیبانی» را می‌زند/ }));
    expect(await screen.findByRole("option", { name: /تیکت — مشتری وارد بخش تیکت‌ها می‌شود/ })).toBeTruthy();
    await user.click(screen.getByRole("option", { name: /مستقیم — مشتری مستقیم به حساب پشتیبانی می‌رود/ }));
    await user.type(await screen.findByLabelText(/لینک یا آیدی پشتیبان/), "@nova_support");
    await user.click(screen.getByRole("button", { name: "ذخیرهٔ دکمهٔ پشتیبانی" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith(SHOP_SAVE, { miniapp_support_mode: "link", miniapp_support_url: "@nova_support" }));
  });

  it("shows the saved link in link mode", async () => {
    get.mockResolvedValue({ ...OVERVIEW, support_button: { ...OVERVIEW.support_button, support_mode: "link", support_url: "https://t.me/nova_support" } });
    render(<TicketsPage />);
    expect(((await screen.findByLabelText(/لینک یا آیدی پشتیبان/)) as HTMLInputElement).value).toBe("https://t.me/nova_support");
  });

  it("is not shown to staff who may not change it", async () => {
    get.mockResolvedValue({ ...OVERVIEW, can_manage_supports: false, support_button: null });
    render(<TicketsPage />);
    await screen.findByText("تیکت‌های پنل");
    expect(screen.queryByText("دکمهٔ پشتیبانی")).toBeNull();
  });
});
