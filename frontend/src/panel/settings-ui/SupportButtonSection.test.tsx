import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const action = vi.fn();

vi.mock("../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../core/api")>();
  return { ...actual, panelAction: (path: string, fields: unknown) => action(path, fields) };
});

import { SupportButtonPointer, SupportButtonSection, supportFieldsFor } from "./SupportButtonSection";

const PATH = "/shop-settings/miniapp-support";
const choice = (mode: string, url = "") => ({ support_mode: mode, support_url: url, support_url_max: 300 });

beforeEach(() => {
  action.mockReset();
  action.mockResolvedValue({ ok: true, message: "ذخیره شد" });
});
afterEach(cleanup);

describe("supportFieldsFor", () => {
  it("sends the link only in link mode, trimmed", () => {
    expect(supportFieldsFor("link", "  @some_support ")).toEqual({ miniapp_support_mode: "link", miniapp_support_url: "@some_support" });
    expect(supportFieldsFor("ticket", "@some_support")).toEqual({ miniapp_support_mode: "ticket", miniapp_support_url: "" });
  });
});

describe("support button settings", () => {
  it("shows no link field in ticket mode and saves ticket mode", async () => {
    const reload = vi.fn();
    render(<SupportButtonSection path={PATH} choice={choice("ticket")} reload={reload} />);
    expect(screen.queryByLabelText(/لینک یا آیدی پشتیبان/)).toBeNull();
    await userEvent.setup().click(screen.getByRole("button", { name: "ذخیرهٔ دکمهٔ پشتیبانی" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith(PATH, { miniapp_support_mode: "ticket", miniapp_support_url: "" }));
    await waitFor(() => expect(reload).toHaveBeenCalled());
  });

  it("shows the saved link in a left-to-right field in link mode and saves it to this shop's endpoint", async () => {
    render(<SupportButtonSection path={PATH} choice={choice("link", "https://t.me/nova")} reload={vi.fn()} />);
    const input = screen.getByLabelText(/لینک یا آیدی پشتیبان/) as HTMLInputElement;
    expect(input.value).toBe("https://t.me/nova");
    expect(input.getAttribute("dir")).toBe("ltr");
    const user = userEvent.setup();
    await user.clear(input);
    await user.type(input, "@new_support");
    await user.click(screen.getByRole("button", { name: "ذخیرهٔ دکمهٔ پشتیبانی" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith(PATH, { miniapp_support_mode: "link", miniapp_support_url: "@new_support" }));
  });

  it("will not save link mode with an empty link", async () => {
    render(<SupportButtonSection path={PATH} choice={choice("link", "")} reload={vi.fn()} />);
    const save = screen.getByRole("button", { name: "ذخیرهٔ دکمهٔ پشتیبانی" });
    expect(save.hasAttribute("disabled") || save.getAttribute("aria-disabled") === "true").toBe(true);
    await userEvent.setup().click(save);
    expect(action).not.toHaveBeenCalled();
  });

  it("reveals the link field when the mode is switched to link", async () => {
    render(<SupportButtonSection path={PATH} choice={choice("ticket", "https://t.me/kept")} reload={vi.fn()} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /«پشتیبانی» را می‌زند/ }));
    await user.click(await screen.findByRole("option", { name: /مستقیم/ }));
    expect(((await screen.findByLabelText(/لینک یا آیدی پشتیبان/)) as HTMLInputElement).value).toBe("https://t.me/kept");
  });
});

describe("the pointer left in the Mini App settings", () => {
  it("holds no form and points to the support page", () => {
    render(<SupportButtonPointer />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByRole("link", { name: "بخش پشتیبانی" }).getAttribute("href")).toBe("/tickets");
  });
});
