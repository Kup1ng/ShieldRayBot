import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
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

import { plainAnswer } from "./faqForm";
import { FaqPage } from "./FaqPage";
import type { FaqData, FaqItem } from "./types";

const ITEM: FaqItem = {
  id: 5,
  question: "چطور تمدید کنم؟",
  answer: "از منوی <b>تمدید</b> اقدام کنید.",
  answer_text: "از منوی تمدید اقدام کنید.",
  button_style: null,
  icon_custom_emoji_id: "",
  is_active: true,
  view_count: 12,
  ticket_count: 3,
  buttons: [{ target: "shop", label: "خرید", url: "", plan: null, style: "" }],
};
const SECOND: FaqItem = { ...ITEM, id: 6, view_count: 0, ticket_count: 0, question: "کیف پول چیست؟", is_active: false, buttons: [] };

function data(patch: Partial<FaqData> = {}): FaqData {
  return {
    items: [ITEM, SECOND],
    max_items: 10,
    can_add: true,
    has_legacy: false,
    inherit_style: "inherit",
    style_options: [{ value: "", label: "پیش‌فرض تلگرام" }, { value: "primary", label: "آبی" }],
    button_target_groups: [{ label: "خرید", targets: [{ value: "shop", label: "خرید سرویس" }] }],
    button_styles: [{ value: "", label: "پیش‌فرض", tone: "default" }],
    button_max: 4,
    button_presets: [],
    button_preset_limit: 5,
    button_plans: [],
    ...patch,
  };
}

beforeEach(() => {
  action.mockReset();
  ask.mockReset();
  get.mockReset();
  ask.mockResolvedValue(true);
  action.mockResolvedValue({ ok: true, message: "" });
  get.mockResolvedValue(data());
});
afterEach(cleanup);

describe("faq page", () => {
  it("lists the questions with their counters and state", async () => {
    render(<FaqPage />);
    expect(await screen.findByText("چطور تمدید کنم؟")).toBeTruthy();
    expect(screen.getByText("۱۲")).toBeTruthy();
    expect(screen.getByText("فعال")).toBeTruthy();
    expect(screen.getByText("پنهان")).toBeTruthy();
  });

  it("shows an empty state when there are no questions", async () => {
    get.mockResolvedValue(data({ items: [] }));
    render(<FaqPage />);
    expect(await screen.findByText("هنوز سوالی اضافه نشده")).toBeTruthy();
  });

  it("turns the add button off at the limit and says why", async () => {
    get.mockResolvedValue(data({ can_add: false, max_items: 2 }));
    render(<FaqPage />);
    await screen.findByText("چطور تمدید کنم؟");
    expect((screen.getByRole("button", { name: "افزودن سوال" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(/به سقف/)).toBeTruthy();
  });

  it("creates a question with the fields and the btn_* rows", async () => {
    const user = userEvent.setup();
    render(<FaqPage />);
    await screen.findByText("چطور تمدید کنم؟");
    await user.click(screen.getByRole("button", { name: "افزودن سوال" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByRole("textbox", { name: /^سوال/ }), "ساعت کاری؟");
    await user.type(within(dialog).getByRole("textbox", { name: /^پاسخ/ }), "همیشه <i>آنلاین</i>");
    await user.click(within(dialog).getByRole("button", { name: "افزودن دکمه" }));
    await user.type(within(dialog).getByRole("textbox", { name: "متن دکمهٔ ۱" }), "پشتیبانی");
    await user.click(within(dialog).getByRole("button", { name: "افزودن سوال" }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    const [path, form] = action.mock.calls[0] as [string, FormData];
    expect(path).toBe("/faq");
    expect(form.get("question")).toBe("ساعت کاری؟");
    expect(form.get("answer")).toBe("همیشه <i>آنلاین</i>");
    expect(form.get("button_style")).toBe("inherit");
    expect(form.get("is_active")).toBe("1");
    expect(form.getAll("btn_target")).toEqual(["shop"]);
    expect(form.getAll("btn_label")).toEqual(["پشتیبانی"]);
    expect(form.getAll("btn_style")).toEqual([""]);
  });

  it("fills the edit dialog from the question and posts to its id", async () => {
    const user = userEvent.setup();
    render(<FaqPage />);
    await screen.findByText("چطور تمدید کنم؟");
    await user.click(screen.getByRole("button", { name: "عملیات چطور تمدید کنم؟" }));
    await user.click(await screen.findByRole("menuitem", { name: "ویرایش" }));
    const dialog = await screen.findByRole("dialog");
    expect((within(dialog).getByRole("textbox", { name: /^سوال/ }) as HTMLInputElement).value).toBe("چطور تمدید کنم؟");
    expect((within(dialog).getByRole("textbox", { name: "متن دکمهٔ ۱" }) as HTMLInputElement).value).toBe("خرید");
    expect(within(dialog).getAllByText("از منوی تمدید اقدام کنید.").length).toBeGreaterThan(0);
    await user.click(within(dialog).getByRole("button", { name: "ذخیرهٔ سوال" }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    expect(action.mock.calls[0][0]).toBe("/faq/5");
  });

  it("moves, hides and deletes from the row menu, asking before the delete", async () => {
    const user = userEvent.setup();
    render(<FaqPage />);
    await screen.findByText("کیف پول چیست؟");
    await user.click(screen.getByRole("button", { name: "عملیات کیف پول چیست؟" }));
    expect(screen.queryByRole("menuitem", { name: "پایین" })).toBeNull();
    await user.click(await screen.findByRole("menuitem", { name: "بالا" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/faq/6/up", {}));
    await user.click(screen.getByRole("button", { name: "عملیات کیف پول چیست؟" }));
    await user.click(await screen.findByRole("menuitem", { name: "نمایش" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/faq/6/show", {}));
    expect(ask).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "عملیات کیف پول چیست؟" }));
    await user.click(await screen.findByRole("menuitem", { name: "حذف" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/faq/6/delete", {}));
    expect(ask).toHaveBeenCalledTimes(1);
  });

  it("does not delete when the confirmation is declined", async () => {
    const user = userEvent.setup();
    ask.mockResolvedValue(false);
    render(<FaqPage />);
    await screen.findByText("کیف پول چیست؟");
    await user.click(screen.getByRole("button", { name: "عملیات کیف پول چیست؟" }));
    await user.click(await screen.findByRole("menuitem", { name: "حذف" }));
    await waitFor(() => expect(ask).toHaveBeenCalled());
    expect(action).not.toHaveBeenCalled();
  });

  it("offers the legacy import only when the server has an old text", async () => {
    const user = userEvent.setup();
    const { unmount } = render(<FaqPage />);
    await screen.findByText("چطور تمدید کنم؟");
    expect(screen.queryByRole("button", { name: "تبدیل به سوال" })).toBeNull();
    unmount();
    get.mockResolvedValue(data({ has_legacy: true }));
    render(<FaqPage />);
    await user.click(await screen.findByRole("button", { name: "تبدیل به سوال" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/faq/import", {}));
  });
});

describe("plainAnswer", () => {
  it("strips tags and never keeps markup", () => {
    expect(plainAnswer('<b>سلام</b> <a href="https://x.test">لینک</a><img src=x onerror=alert(1)>')).toBe("سلام لینک");
  });
});
