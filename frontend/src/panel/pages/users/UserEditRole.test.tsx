import { toast } from "@heroui/react";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppToastProvider } from "@/components/feedback/AppToast";

const action = vi.fn();
const ask = vi.fn();

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelAction: (path: string, fields: unknown) => action(path, fields) };
});
vi.mock("../../core/confirm", () => ({ confirm: (message: string, options: unknown) => ask(message, options) }));

import type { UserEdit } from "./types";
import { EditBody } from "./UserEditPage";

function edit(patch: Partial<UserEdit> = {}, role = "user"): UserEdit {
  return {
    user: { id: 7, name: "مشتری", username: "", telegram_id: 7007, role, is_blocked: false, is_demo: false },
    tag: { key: "", label: "", color: "" } as unknown as UserEdit["tag"],
    color_tags: [],
    note: "",
    wallet: { balance: 0, nonce: "n", transactions: [] },
    services: [],
    plans: [],
    can: { manage: true, demo: false, private_marks: false, view_services: false, pg_create: false, pg_update: false, pg_delete: false, assign_existing_service: false, delete_user: false },
    shop_wallet: null,
    shop_block: null,
    points: { balance: 0 },
    shop_points: null,
    platform_points: null,
    ...patch,
  };
}

function mount(data: UserEdit) {
  render(
    <>
      <AppToastProvider />
      <EditBody edit={data} reload={vi.fn()} />
    </>,
  );
}

async function chooseRole(ui: ReturnType<typeof userEvent.setup>, label: string) {
  await ui.click(screen.getByRole("button", { name: /نقش جدید/ }));
  await ui.click(await screen.findByRole("option", { name: label }));
}

beforeEach(() => {
  action.mockReset();
  ask.mockReset();
  ask.mockResolvedValue(true);
  action.mockResolvedValue({ ok: true, message: "انجام شد" });
});

afterEach(() => {
  cleanup();
  toast.clear();
});

describe("the role change", () => {
  it("offers no reseller package when the role is changed to reseller", async () => {
    mount(edit());
    const ui = userEvent.setup();
    await chooseRole(ui, "نماینده");
    expect(screen.queryByText("پلن نمایندگی")).toBeNull();
  });

  it("posts only the role", async () => {
    mount(edit());
    const ui = userEvent.setup();
    await chooseRole(ui, "نماینده");
    await ui.click(screen.getByRole("button", { name: "اعمال نقش" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/users/7/role", { role: "reseller" }));
  });

  it("posts nothing when the question is declined", async () => {
    ask.mockResolvedValue(false);
    mount(edit());
    const ui = userEvent.setup();
    await chooseRole(ui, "نماینده");
    await ui.click(screen.getByRole("button", { name: "اعمال نقش" }));
    await waitFor(() => expect(ask).toHaveBeenCalled());
    expect(action).not.toHaveBeenCalled();
  });

  it("never offers «مدیر»: only ADMIN_IDS in the bot settings makes a bot admin", async () => {
    mount(edit());
    const ui = userEvent.setup();
    await ui.click(screen.getByRole("button", { name: /نقش جدید/ }));
    expect(await screen.findByRole("option", { name: "کاربر" })).toBeTruthy();
    expect(screen.queryByRole("option", { name: "مدیر" })).toBeNull();
  });

  it("locks a bot admin's role and points to the bot settings", () => {
    mount(edit({ user: { ...edit().user, role: "admin", bot_admin: true } }));
    expect(screen.getByText(/از این فرم عوض نمی‌شود/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "تنظیمات ربات" }).getAttribute("href")).toBe("/settings?tab=bot");
    expect(screen.queryByRole("button", { name: "اعمال نقش" })).toBeNull();
  });
});
