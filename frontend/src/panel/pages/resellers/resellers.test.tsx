import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const action = vi.fn();
const ask = vi.fn();
const get = vi.fn();

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelAction: (path: string, fields: unknown) => action(path, fields), panelGet: (path: string) => get(path) };
});
vi.mock("../../core/confirm", () => ({ confirm: (message: string, options: unknown) => ask(message, options) }));
vi.mock("../../layout/PanelShell", () => ({ PanelShell: ({ children }: { children: React.ReactNode }) => <>{children}</> }));

import { ApplicationsPage, eligibleFor } from "./ApplicationsPage";
import { CreateDialog } from "./CreateDialogs";
import { ReasonDialog } from "./ReasonDialog";
import { rowActions } from "./ResellersTable";
import { shopsText } from "./ShopReviewPage";
import type { ApplicationRow, CreateOptions, ResellerRow } from "./types";

beforeEach(() => {
  action.mockReset();
  ask.mockReset();
  get.mockReset();
  ask.mockResolvedValue(true);
});

afterEach(cleanup);

const ROW: ResellerRow = {
  user_id: 3,
  name: "فروشگاه",
  telegram_id: 303,
  role: "reseller",
  tag: { key: "green", title: "مطمئن" },
  status: "active",
  bot_username: null,
  web_username: null,
  setup: "none",
  wallet_balance: 0,
};

const HANDLERS = { onEdit: vi.fn(), onTag: vi.fn(), onDeleteShop: vi.fn(), onDeleteUser: vi.fn(), onHold: vi.fn() };

describe("reseller row actions", () => {
  it("offers the owner the whole menu", () => {
    expect(rowActions(ROW, HANDLERS).map((a) => a.id)).toEqual(["edit", "tag", "delete_shop", "delete_user"]);
  });
});

describe("reason dialog", () => {
  const request = (onConfirm: (reason: string) => Promise<unknown>) => ({ title: "حذف نمایندگی", text: "حذف شود؟", reasonLabel: "علت حذف", confirmLabel: "حذف", onConfirm });

  it("keeps the confirm button off until the reason has three characters", async () => {
    const onConfirm = vi.fn().mockResolvedValue(undefined);
    render(<ReasonDialog request={request(onConfirm)} onClose={() => undefined} />);
    const button = await screen.findByRole("button", { name: "حذف" });
    expect(button.hasAttribute("disabled") || button.getAttribute("aria-disabled") === "true").toBe(true);
    await userEvent.type(screen.getByLabelText("علت حذف"), "ab");
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it("passes the trimmed reason on", async () => {
    const onConfirm = vi.fn().mockResolvedValue(undefined);
    const onClose = vi.fn();
    render(<ReasonDialog request={request(onConfirm)} onClose={onClose} />);
    await userEvent.type(await screen.findByLabelText("علت حذف"), "  تخلف  ");
    await userEvent.click(screen.getByRole("button", { name: "حذف" }));
    await waitFor(() => expect(onConfirm).toHaveBeenCalledWith("تخلف"));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
  });
});

describe("applications", () => {
  const rows: ApplicationRow[] = [
    { id: 1, user_id: 1, user_name: "a", telegram_id: 1, note: "فروش در شهر ما", status: "awaiting_approval", ops: ["approve", "reject"] },
    { id: 2, user_id: 2, user_name: "b", telegram_id: 2, note: "", status: "rejected", ops: [] },
    { id: 3, user_id: 3, user_name: "c", telegram_id: 3, note: "", status: "approved", ops: [] },
  ];

  it("counts only the rows that accept the operation", () => {
    const all = new Set([1, 2, 3]);
    expect(eligibleFor(rows, all, "approve")).toEqual([1]);
    expect(eligibleFor(rows, all, "reject")).toEqual([1]);
  });

  it("shows the applicant's note and no package or price", async () => {
    get.mockResolvedValue({ rows });
    render(<ApplicationsPage />);
    expect((await screen.findAllByText("فروش در شهر ما")).length).toBeGreaterThan(0);
    expect(screen.getByRole("columnheader", { name: "یادداشت" })).toBeTruthy();
    expect(screen.queryByRole("columnheader", { name: "مبلغ" })).toBeNull();
    expect(screen.queryByRole("columnheader", { name: "پلن" })).toBeNull();
  });
});

describe("owner create dialog", () => {
  const options: CreateOptions = { feature_perms: [{ key: "orders", label: "سفارش‌ها" }], color_tags: [{ key: "green", title: "مطمئن" }] };

  it("grants a shop with the telegram id, tag and permissions only", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(options);
    action.mockResolvedValue({ ok: true, message: "" });
    render(<CreateDialog open onClose={() => undefined} onDone={() => undefined} />);
    await user.type(await screen.findByRole("textbox", { name: /آیدی عددی یا یوزرنیم تلگرام/ }), "123456");
    expect(screen.queryByText("پلن نمایندگی")).toBeNull();
    expect(screen.queryByText(/پاسارگارد/)).toBeNull();
    await user.click(screen.getByRole("button", { name: "ذخیره و ارسال اطلاعات" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/resellers", { telegram_id: "123456", color_tag: "green", perm_orders: true }));
  });
});

describe("owner create dialog telegram id", () => {
  it("accepts a @username and sends it as typed", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue({ feature_perms: [], color_tags: [{ key: "green", title: "مطمئن" }] } satisfies CreateOptions);
    action.mockResolvedValue({ ok: true, message: "" });
    render(<CreateDialog open onClose={() => undefined} onDone={() => undefined} />);
    await user.type(await screen.findByRole("textbox", { name: /آیدی عددی یا یوزرنیم تلگرام/ }), "@shop_owner");
    await user.click(screen.getByRole("button", { name: "ذخیره و ارسال اطلاعات" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/resellers", { telegram_id: "@shop_owner", color_tag: "green" }));
  });
});

describe("shop review", () => {
  it("names the platform for an empty shop", () => {
    expect(shopsText([null, 5])).toBe("پلتفرم، ۵");
    expect(shopsText([])).toBe("—");
  });
});
