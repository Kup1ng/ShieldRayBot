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

import { EditProfileForm } from "../resellers/EditProfileForm";
import { rowActions } from "../resellers/ResellersTable";
import type { ResellerEdit, ResellerRow } from "../resellers/types";
import type { UserCard, UserEdit, UserRow, UsersList } from "../users/types";
import { UserCardModal } from "../users/UserCardModal";
import { EditBody } from "../users/UserEditPage";
import { UsersContent } from "../users/UsersPage";
import { AccountHoldSection } from "./AccountHoldSection";
import { DISABLE_LABEL, ENABLE_LABEL, holdChip, holdPath } from "./accountHold";
import type { HoldDetail, HoldPanel } from "./types";

const HOSTILE = "<img src=x onerror=alert(1)>";

beforeEach(() => {
  get.mockReset();
  action.mockReset();
  ask.mockReset();
  ask.mockResolvedValue(true);
  action.mockResolvedValue({ ok: true, message: "انجام شد" });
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

function user(id: number, patch: Partial<UserRow> = {}): UserRow {
  return {
    id,
    telegram_id: 9000 + id,
    name: `مشتری ${id.toLocaleString("fa-IR")}`,
    message_name: `مشتری ${id.toLocaleString("fa-IR")}`,
    username: "",
    role: "user",
    is_demo: false,
    is_blocked: false,
    tag: { key: "green", title: "مطمئن" },
    has_alert: false,
    service_count: 0,
    services: [],
    volume_text: "",
    expire_text: "",
    expire_tone: "",
    days_left: null,
    wallet_balance: 0,
    can_message: false,
    can_renew: false,
    bulk_ops: [],
    ...patch,
  };
}

function list(rows: UserRow[]): UsersList {
  return {
    filter: "all",
    q: "",
    color: "",
    focus_uid: null,
    counts: { total: rows.length, expiring: 0, low_volume: 0, no_service: 0, blocked: 0, alerts: 0 },
    color_tags: [],
    can: { manage: false, provision: false, edit_services: true, pg_update: false, account_hold: true },
    rows,
  };
}

const HOLD: HoldDetail = { status: "held", reason: "تخلف مالی", actor: "owner1", turned_off: 3, already_off: 1, waiting: 0, releasable: true };

async function openMenu(ui: ReturnType<typeof userEvent.setup>, name: string) {
  await ui.click(await screen.findByRole("button", { name }));
}

describe("account hold in the users list", () => {
  it("disables only with a reason of three characters, says what will happen, and posts action and reason", async () => {
    get.mockResolvedValue(list([user(5, { account_hold_ops: ["disable"] })]));
    const ui = userEvent.setup();
    mount(<UsersContent />);
    await openMenu(ui, "عملیات مشتری ۵");
    await ui.click(await screen.findByRole("menuitem", { name: DISABLE_LABEL }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/همین حالا خاموش می‌شوند/)).toBeTruthy();
    const submit = within(dialog).getByRole("button", { name: DISABLE_LABEL });
    const reason = within(dialog).getByRole("textbox", { name: /علت غیرفعال‌سازی/ });
    await ui.type(reason, "ab");
    expect(submit.hasAttribute("disabled") || submit.getAttribute("aria-disabled") === "true").toBe(true);
    await ui.type(reason, "c");
    await ui.click(submit);
    await waitFor(() => expect(action).toHaveBeenCalledWith("/users/5/account-hold", { action: "disable", reason: "abc" }));
    await waitFor(() => expect(get.mock.calls.length).toBeGreaterThan(1));
  });

  it("posts nothing when the reason dialog is cancelled", async () => {
    get.mockResolvedValue(list([user(5, { account_hold_ops: ["disable"] })]));
    const ui = userEvent.setup();
    mount(<UsersContent />);
    await openMenu(ui, "عملیات مشتری ۵");
    await ui.click(await screen.findByRole("menuitem", { name: DISABLE_LABEL }));
    await ui.click(await screen.findByRole("button", { name: "انصراف" }));
    expect(action).not.toHaveBeenCalled();
  });

  it("shows the hold chip and offers the release after a confirmation", async () => {
    get.mockResolvedValue(list([user(6, { account_hold: { status: "held", releasable: true }, account_hold_ops: ["enable"] })]));
    const ui = userEvent.setup();
    mount(<UsersContent />);
    expect(await screen.findByText("غیرفعال کامل")).toBeTruthy();
    await openMenu(ui, "عملیات مشتری ۶");
    expect(screen.queryByRole("menuitem", { name: DISABLE_LABEL })).toBeNull();
    await ui.click(await screen.findByRole("menuitem", { name: ENABLE_LABEL }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/users/6/account-hold", { action: "enable" }));
    expect(ask).toHaveBeenCalledTimes(1);
  });

  it("does not release when the confirmation is declined", async () => {
    ask.mockResolvedValue(false);
    get.mockResolvedValue(list([user(6, { account_hold: { status: "held", releasable: true }, account_hold_ops: ["enable"] })]));
    const ui = userEvent.setup();
    mount(<UsersContent />);
    await openMenu(ui, "عملیات مشتری ۶");
    await ui.click(await screen.findByRole("menuitem", { name: ENABLE_LABEL }));
    await waitFor(() => expect(ask).toHaveBeenCalled());
    expect(action).not.toHaveBeenCalled();
  });

  it("offers nothing for a row the staff member may not hold, or a hold they cannot release", async () => {
    get.mockResolvedValue(list([user(7, { account_hold_ops: [] }), user(8, { account_hold: { status: "held", releasable: false }, account_hold_ops: [] })]));
    const ui = userEvent.setup();
    mount(<UsersContent />);
    await openMenu(ui, "عملیات مشتری ۷");
    expect(screen.queryByRole("menuitem", { name: DISABLE_LABEL })).toBeNull();
    expect(screen.queryByRole("menuitem", { name: ENABLE_LABEL })).toBeNull();
    expect(await screen.findByText("غیرفعال کامل")).toBeTruthy();
  });
});

describe("account hold section", () => {
  const panel = (patch: Partial<HoldPanel> = {}): HoldPanel => ({ scope: "platform", ops: ["enable"], hold: HOLD, ...patch });

  it("shows status, reason, actor and the counts in Persian digits, with hostile text as text", async () => {
    const { container } = mount(<AccountHoldSection kind="customer" id={5} name="علی" panel={panel({ hold: { ...HOLD, reason: HOSTILE, actor: "<b>x</b>", waiting: 12 } })} onDone={() => undefined} />);
    expect(await screen.findByText(HOSTILE, { exact: false })).toBeTruthy();
    expect(container.querySelector("img[onerror]")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(screen.getByText("در انتظار پنل").nextElementSibling?.textContent).toBe("۱۲");
    expect(screen.getByText("خاموش‌شده با این کار").nextElementSibling?.textContent).toBe("۳");
    expect(screen.getByText("از قبل خاموش (روشن نمی‌شود)").nextElementSibling?.textContent).toBe("۱");
    expect(screen.getByText("غیرفعال کامل")).toBeTruthy();
  });

  it("releases a customer through a confirmation and reloads", async () => {
    const done = vi.fn();
    const ui = userEvent.setup();
    mount(<AccountHoldSection kind="customer" id={5} name="علی" panel={panel()} onDone={done} />);
    await ui.click(await screen.findByRole("button", { name: ENABLE_LABEL }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/users/5/account-hold", { action: "enable" }));
    expect(ask).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(done).toHaveBeenCalled());
  });

  it("posts a shop's hold to the resellers endpoint", async () => {
    const ui = userEvent.setup();
    mount(<AccountHoldSection kind="shop" id={9} name="فروشگاه" panel={panel({ ops: ["disable"], hold: null })} onDone={() => undefined} />);
    await ui.click(await screen.findByRole("button", { name: DISABLE_LABEL }));
    await ui.type(await screen.findByRole("textbox", { name: /علت غیرفعال‌سازی/ }), "تخلف");
    await ui.click(within(await screen.findByRole("dialog")).getByRole("button", { name: DISABLE_LABEL }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/resellers/9/account-hold", { action: "disable", reason: "تخلف" }));
  });

  it("explains a hold that another party placed and offers no action", async () => {
    mount(<AccountHoldSection kind="customer" id={5} name="علی" panel={panel({ ops: [], hold: { ...HOLD, releasable: false } })} onDone={() => undefined} />);
    expect(await screen.findByText(/مالک یا فروشگاه دیگری/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: ENABLE_LABEL })).toBeNull();
    expect(screen.queryByRole("button", { name: DISABLE_LABEL })).toBeNull();
  });
});

describe("account hold of a reseller", () => {
  const ROW: ResellerRow = {
    user_id: 3, name: "فروشگاه", telegram_id: 303, role: "reseller", tag: { key: "green", title: "مطمئن" }, status: "active",
    bot_username: null, web_username: null, setup: "none", wallet_balance: 0,
  };
  const handlers = { onEdit: vi.fn(), onTag: vi.fn(), onDeleteShop: vi.fn(), onDeleteUser: vi.fn(), onHold: vi.fn() };

  it("puts the hold action in the row menu only when the server offers it", () => {
    expect(rowActions(ROW, handlers).map((a) => a.id)).toEqual(["edit", "tag", "delete_shop", "delete_user"]);
    const disable = rowActions({ ...ROW, account_hold_ops: ["disable"] }, handlers);
    expect(disable.map((a) => a.id)).toEqual(["edit", "tag", "hold_disable", "delete_shop", "delete_user"]);
    disable.find((a) => a.id === "hold_disable")?.onAction();
    expect(handlers.onHold).toHaveBeenCalledWith(expect.objectContaining({ user_id: 3 }), "disable");
    expect(rowActions({ ...ROW, account_hold_ops: ["enable"] }, handlers).some((a) => a.id === "hold_enable")).toBe(true);
  });

  const edit = (hold: HoldPanel | null): ResellerEdit => ({
    user: { id: 3, name: "فروشگاه", telegram_id: 303, role: "reseller", wallet_balance: 0, color_tag: "green" },
    profile: { web_username: null, bot_username: null, bot_admin_ids: "", is_active: false },
    feature_perms: [],
    selected_perms: [],
    miniapp_status: "",
    color_tags: [],
    topup_nonce: "n",
    account_hold: hold,
  });

  it("locks the active switch while a hold is open and says why", () => {
    mount(<EditProfileForm data={edit({ scope: "platform", ops: ["enable"], hold: HOLD })} onSettled={() => undefined} />);
    const toggle = screen.getByRole("switch", { name: /نماینده فعال/ });
    expect(toggle.hasAttribute("disabled") || toggle.getAttribute("aria-disabled") === "true" || (toggle as HTMLInputElement).disabled).toBe(true);
    expect(screen.getByText(/تا «فعال‌سازی دوباره» از فهرست نمایندگان روشن نمی‌شود/)).toBeTruthy();
  });

  it("leaves the switch free when there is no hold", () => {
    mount(<EditProfileForm data={edit({ scope: "platform", ops: ["disable"], hold: null })} onSettled={() => undefined} />);
    const toggle = screen.getByRole("switch", { name: /نماینده فعال/ }) as HTMLInputElement;
    expect(toggle.disabled).toBe(false);
    expect(screen.queryByText(/فعال‌سازی دوباره/)).toBeNull();
  });
});

describe("account hold on the customer's screens", () => {
  function userEdit(hold: HoldPanel | null): UserEdit {
    return {
      user: { id: 7, name: "مشتری", username: "", telegram_id: 7007, role: "user", is_blocked: false, is_demo: false },
      tag: { key: "green", title: "مطمئن" },
      color_tags: [], note: "", wallet: { balance: 0, nonce: "n", transactions: [] }, services: [], plans: [],
      can: { manage: false, demo: false, private_marks: false, view_services: false, pg_create: false, pg_update: false, pg_delete: false, assign_existing_service: false, delete_user: false },
      shop_wallet: null, shop_block: null, points: { balance: 0 }, shop_points: null, platform_points: null, account_hold: hold,
    };
  }

  it("shows the section on the edit screen with its action, and nothing when the server sends none", async () => {
    const view = mount(<EditBody edit={userEdit({ scope: "platform", ops: ["disable"], hold: null })} reload={vi.fn()} />);
    expect(await screen.findByRole("button", { name: DISABLE_LABEL })).toBeTruthy();
    view.unmount();
    mount(<EditBody edit={userEdit(null)} reload={vi.fn()} />);
    expect(screen.queryByRole("button", { name: DISABLE_LABEL })).toBeNull();
  });

  it("shows the open hold on the edit screen and posts the release to the customer's endpoint", async () => {
    mount(<EditBody edit={userEdit({ scope: "platform", ops: ["enable"], hold: HOLD })} reload={vi.fn()} />);
    await userEvent.setup().click(await screen.findByRole("button", { name: ENABLE_LABEL }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/users/7/account-hold", { action: "enable" }));
  });

  it("shows the hold's reason and counts on the customer card", async () => {
    const card: UserCard = {
      user: { id: 7, name: "علی", username: "", telegram_id: 1, role: "user", is_blocked: false, is_demo: false, message_name: "علی" },
      risk_tag: null, wallet_balance: 0, points_balance: 0, paid_total: 0, paid_count: 0, joined: "", services: [], edit_target: null, can_message: false,
      opened_from: "users", account_hold: { scope: "platform", ops: [], hold: { ...HOLD, reason: HOSTILE } },
    };
    get.mockResolvedValue(card);
    mount(<UserCardModal userId={7} page="users" onClose={vi.fn()} onMessage={vi.fn()} />);
    const section = await screen.findByRole("region", { name: "غیرفعال‌سازی کامل" });
    expect(within(section).getByText(HOSTILE)).toBeTruthy();
    expect(section.textContent).toContain("۳");
    expect(document.querySelector("img[onerror]")).toBeNull();
  });
});

describe("account hold helpers", () => {
  it("builds the endpoint of a customer and of a shop", () => {
    expect(holdPath("customer", 5)).toBe("/users/5/account-hold");
    expect(holdPath("shop", 9)).toBe("/resellers/9/account-hold");
  });

  it("names the three states and nothing else", () => {
    expect(holdChip("applying")?.color).toBe("warning");
    expect(holdChip("held")?.label).toBe("غیرفعال کامل");
    expect(holdChip("releasing")?.color).toBe("warning");
    expect(holdChip("released")).toBeNull();
    expect(holdChip(null)).toBeNull();
  });
});
