import { toast } from "@heroui/react";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppToastProvider } from "@/components/feedback/AppToast";

const get = vi.fn();

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelGet: (path: string) => get(path), panelAction: vi.fn() };
});
vi.mock("../../core/confirm", () => ({ confirm: () => Promise.resolve(true) }));

import type { EditService, UserEdit, UserRow, UsersList } from "./types";
import { EditBody } from "./UserEditPage";
import { UsersContent } from "./UsersPage";

/** The flags the server sends a shop session: it may remove a service but never give time, volume or a plan for free. */
const SHOP_LIST_CAN: UsersList["can"] = { manage: false, provision: false, edit_services: true, pg_update: false };
const OWNER_LIST_CAN: UsersList["can"] = { manage: true, provision: true, edit_services: true, pg_update: true };
const SHOP_EDIT_CAN: UserEdit["can"] = { manage: false, demo: false, private_marks: false, view_services: true, pg_create: false, pg_update: false, pg_delete: true, assign_existing_service: false, delete_user: false };
const OWNER_EDIT_CAN: UserEdit["can"] = { ...SHOP_EDIT_CAN, manage: true, pg_create: true, pg_update: true };

const SERVICE: EditService = {
  id: 31,
  title: "سرویس یک‌ماهه",
  pg_username: "u31",
  plan_id: 4,
  status_text: "فعال",
  is_active: true,
  error: "",
  volume_text: "۲۰ گیگ",
  remain_text: "۵ گیگ",
  time_label: "۱۰ روز",
  has_link: false,
  is_external: false,
};

function row(patch: Partial<UserRow> = {}): UserRow {
  return {
    id: 5,
    telegram_id: 9005,
    name: "مشتری ۵",
    message_name: "مشتری ۵",
    username: "",
    role: "user",
    is_demo: false,
    is_blocked: false,
    tag: { key: "green", title: "مطمئن" },
    has_alert: false,
    service_count: 1,
    services: [{ id: 50, label: "ماهانه · svc", plan_name: "ماهانه", pg_username: "svc", volume_text: "۵۰ گیگ", expire_text: "۳ روز", expire_tone: "warn", days_left: 3, has_alert: false }],
    volume_text: "۵۰ گیگ",
    expire_text: "۳ روز",
    expire_tone: "warn",
    days_left: 3,
    wallet_balance: 0,
    can_message: true,
    can_renew: false,
    bulk_ops: [],
    ...patch,
  };
}

function list(can: UsersList["can"], rows: UserRow[]): UsersList {
  return {
    filter: "all",
    q: "",
    color: "",
    focus_uid: null,
    counts: { total: rows.length, expiring: 0, low_volume: 0, no_service: 0, blocked: 0, alerts: 0 },
    color_tags: [{ key: "green", title: "مطمئن" }],
    can,
    rows,
  };
}

function edit(can: UserEdit["can"]): UserEdit {
  return {
    user: { id: 7, name: "مشتری", username: "", telegram_id: 7007, role: "user", is_blocked: false, is_demo: false },
    tag: { key: "", label: "", color: "" } as unknown as UserEdit["tag"],
    color_tags: [],
    note: "",
    wallet: { balance: 0, nonce: "n", transactions: [] },
    services: [SERVICE],
    plans: [{ id: 4, label: "یک‌ماهه" }],
    can,
    shop_wallet: null,
    shop_block: null,
    points: { balance: 0 },
    shop_points: null,
    platform_points: null,
  };
}

beforeEach(() => {
  get.mockReset();
  window.history.replaceState(null, "", "/users");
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

describe("users list for a shop session", () => {
  it("has no «کاربر جدید» button, which is the Owner's way to give a plan for free", async () => {
    get.mockResolvedValue(list(SHOP_LIST_CAN, [row()]));
    mount(<UsersContent />);
    await screen.findByText("مشتری ۵");
    expect(screen.queryByRole("button", { name: /کاربر جدید/ })).toBeNull();
  });

  it("has no quick renewal in the row menu, but still lets the shop message the customer", async () => {
    get.mockResolvedValue(list(SHOP_LIST_CAN, [row()]));
    const ui = userEvent.setup();
    mount(<UsersContent />);
    await screen.findByText("مشتری ۵");
    await ui.click(screen.getByRole("button", { name: "عملیات مشتری ۵" }));
    await screen.findByRole("menuitem", { name: "پیام" });
    expect(screen.queryByRole("menuitem", { name: "تمدید سریع" })).toBeNull();
  });

  it("shows no group bar for selected customers when the server offers no group action, so there is no group renewal", async () => {
    get.mockResolvedValue(list(SHOP_LIST_CAN, [row()]));
    const ui = userEvent.setup();
    mount(<UsersContent />);
    await screen.findByText("مشتری ۵");
    await ui.click(screen.getAllByRole("checkbox")[1] as HTMLElement);
    expect(screen.queryByRole("toolbar", { name: "عملیات گروهی" })).toBeNull();
  });

  it("shows the Owner the group bar with the group renewal, as the control", async () => {
    get.mockResolvedValue(list(OWNER_LIST_CAN, [row({ can_renew: true, bulk_ops: ["block", "renew", "delete"] })]));
    const ui = userEvent.setup();
    mount(<UsersContent />);
    await screen.findByText("مشتری ۵");
    await ui.click(screen.getAllByRole("checkbox")[1] as HTMLElement);
    const bar = await screen.findByRole("toolbar", { name: "عملیات گروهی" });
    expect(bar.textContent).toContain("تمدید");
  });

  it("offers the Owner both, as the control", async () => {
    get.mockResolvedValue(list(OWNER_LIST_CAN, [row({ can_renew: true })]));
    const ui = userEvent.setup();
    mount(<UsersContent />);
    await screen.findByText("مشتری ۵");
    expect(screen.getByRole("button", { name: /کاربر جدید/ })).toBeTruthy();
    await ui.click(screen.getByRole("button", { name: "عملیات مشتری ۵" }));
    expect(await screen.findByRole("menuitem", { name: "تمدید سریع" })).toBeTruthy();
  });
});

describe("customer edit screen for a shop session", () => {
  it("keeps the delete button but has no renewal, no change of the remaining volume or time, and no plan assignment", () => {
    mount(<EditBody edit={edit(SHOP_EDIT_CAN)} reload={vi.fn()} />);
    expect(screen.getByRole("button", { name: "حذف سرویس" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "تمدید" })).toBeNull();
    expect(screen.queryByRole("button", { name: "تغییر مانده" })).toBeNull();
    expect(screen.queryByText("اختصاص پلن جدید")).toBeNull();
  });

  it("shows the Owner the renewal, the change of the remaining amount and the plan assignment, as the control", () => {
    mount(<EditBody edit={edit(OWNER_EDIT_CAN)} reload={vi.fn()} />);
    expect(screen.getByRole("button", { name: "تمدید" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "تغییر مانده" })).toBeTruthy();
    expect(screen.getByText("اختصاص پلن جدید")).toBeTruthy();
  });
});
