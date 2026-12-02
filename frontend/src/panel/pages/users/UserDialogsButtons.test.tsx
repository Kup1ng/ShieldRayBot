import { toast } from "@heroui/react";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppToastProvider } from "@/components/feedback/AppToast";

const get = vi.fn();
const action = vi.fn();

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelGet: (path: string) => get(path), panelAction: (path: string, fields: unknown) => action(path, fields) };
});

import { pageData } from "../marketing/groupMessage/testData";
import { MessageDialog } from "./UserDialogs";

const DM_PATH = "/api/panel/message-buttons/dm";

/** What the direct-message editor endpoint returns: no plans, but the renewal of the recipient's service. */
function editorData() {
  const { button_target_groups, button_styles, button_max, button_presets, button_preset_limit } = pageData();
  return {
    button_target_groups: [...button_target_groups, { label: "حساب کاربر", targets: [{ value: "renew", label: "تمدید سرویس" }] }],
    button_styles,
    button_max,
    button_presets,
    button_preset_limit,
  };
}

beforeEach(() => {
  get.mockReset();
  action.mockReset();
  action.mockResolvedValue({ ok: true, message: "پیام ارسال شد" });
});

afterEach(() => {
  cleanup();
  toast.clear();
});

function mount(onClose = vi.fn()) {
  render(
    <>
      <AppToastProvider />
      <MessageDialog target={{ id: 7, name: "علی" }} onClose={onClose} />
    </>,
  );
  return onClose;
}

describe("the direct message with buttons", () => {
  it("loads the editor when the dialog opens and posts the buttons with the text", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(editorData());
    mount();
    await user.type(await screen.findByRole("textbox", { name: "متن پیام" }), "سلام");
    await user.click(await screen.findByRole("button", { name: "افزودن دکمه" }));
    await user.click(screen.getByRole("button", { name: /مقصد دکمهٔ ۱/ }));
    await user.click(await screen.findByRole("option", { name: "تمدید سرویس" }));
    await user.click(screen.getByRole("button", { name: "ارسال" }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    expect(get).toHaveBeenCalledWith(DM_PATH);
    const [path, form] = action.mock.calls[0] as [string, FormData];
    expect(path).toBe("/users/7/message");
    expect(form.get("body")).toBe("سلام");
    expect(form.getAll("btn_target")).toEqual(["renew"]);
    expect(form.getAll("btn_label")).toEqual([""]);
    expect(form.getAll("btn_plan")).toEqual([""]);
  });

  it("loads a saved set from its chip", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(editorData());
    mount();
    await user.click(await screen.findByRole("button", { name: "تمدید و پشتیبانی" }));
    expect(screen.getByRole("textbox", { name: "متن دکمهٔ ۱" })).toHaveProperty("value", "تمدید");
    expect(screen.getByRole("textbox", { name: "متن دکمهٔ ۲" })).toBeTruthy();
  });

  it("posts the text alone, as before, when no button is added", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(editorData());
    mount();
    await user.type(await screen.findByRole("textbox", { name: "متن پیام" }), "سلام");
    await screen.findByRole("button", { name: "افزودن دکمه" });
    await user.click(screen.getByRole("button", { name: "ارسال" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/users/7/message", { body: "سلام" }));
  });

  it("still sends text only when the editor cannot be loaded", async () => {
    const user = userEvent.setup();
    get.mockRejectedValue(new Error("خطا"));
    mount();
    await user.type(await screen.findByRole("textbox", { name: "متن پیام" }), "سلام");
    await user.click(screen.getByRole("button", { name: "ارسال" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/users/7/message", { body: "سلام" }));
    expect(screen.queryByRole("button", { name: "افزودن دکمه" })).toBeNull();
  });

  it("ignores an answer that is not the editor's data", async () => {
    get.mockResolvedValue({ unexpected: true });
    mount();
    await screen.findByRole("textbox", { name: "متن پیام" });
    await waitFor(() => expect(get).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: "افزودن دکمه" })).toBeNull();
  });
});
