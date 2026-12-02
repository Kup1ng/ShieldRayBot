import { toast } from "@heroui/react";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppToastProvider } from "@/components/feedback/AppToast";

const get = vi.fn();
const action = vi.fn();
const ask = vi.fn();

vi.mock("../../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../../core/api")>();
  return { ...actual, panelGet: (path: string) => get(path), panelAction: (path: string, fields: unknown) => action(path, fields) };
});
vi.mock("../../../core/confirm", () => ({ confirm: (message: string, options: unknown) => ask(message, options) }));
vi.mock("../../../layout/PanelShell", () => ({ PanelShell: ({ children }: { children: React.ReactNode }) => <>{children}</> }));

import { ChannelsPage } from "./ChannelsPage";
import { channel, listData, post, TOKEN } from "./testData";
import type { ChannelsData } from "./types";

const HOSTILE = "<img src=x onerror=alert(1)>";
const assign = vi.fn();

/** The address the page reads; `assign` records the pages it moves to. */
function visit(pathname: string) {
  vi.stubGlobal("location", { pathname, search: "", hash: "", assign });
}

beforeEach(() => {
  get.mockReset();
  action.mockReset();
  ask.mockReset();
  assign.mockReset();
  ask.mockResolvedValue(true);
  action.mockResolvedValue({ ok: true, message: "انجام شد" });
  visit("/shop-channels");
});

afterEach(() => {
  cleanup();
  toast.clear();
  vi.unstubAllGlobals();
});

function mount(data: ChannelsData = listData()) {
  get.mockResolvedValue(data);
  return render(
    <>
      <AppToastProvider />
      <ChannelsPage />
    </>,
  );
}

function sent(call = 0): FormData {
  return action.mock.calls[call][1] as FormData;
}

async function openRowMenu(ui: ReturnType<typeof userEvent.setup>, name: string) {
  await ui.click(await screen.findByRole("button", { name }));
}

describe("channels page data", () => {
  it("reads the shop's endpoint from the address and the owner's from its own", async () => {
    mount();
    await screen.findByRole("grid", { name: "کانال‌های متصل" });
    expect(get).toHaveBeenCalledWith("/api/panel/shop-channels");
    cleanup();
    visit("/channels");
    mount();
    await waitFor(() => expect(get).toHaveBeenLastCalledWith("/api/panel/channels"));
  });

  it("shows channels, status, history and its figures in Persian digits", async () => {
    mount();
    const table = await screen.findByRole("grid", { name: "کانال‌های متصل" });
    expect(within(table).getByText("فعال")).toBeTruthy();
    expect(within(table).getByText("قابل فوروارد")).toBeTruthy();
    const history = screen.getByRole("grid", { name: "پست‌های اخیر" });
    expect(within(history).getByText("تخفیف ویژهٔ امشب")).toBeTruthy();
    expect(within(history).getAllByText("۴۰").length).toBeGreaterThan(0);
    expect(within(history).getAllByText("۱۲").length).toBeGreaterThan(0);
  });

  it("renders hostile titles and snippets as text and links only safe addresses", async () => {
    const { container } = mount(listData({ channels: [channel({ title: HOSTILE, url: "javascript:alert(1)" })], history: [post({ text_snippet: HOSTILE, channel_title: HOSTILE, link: "javascript:alert(1)" })] }));
    expect((await screen.findAllByText(HOSTILE)).length).toBeGreaterThan(0);
    expect(container.querySelector("img[onerror]")).toBeNull();
    expect(container.querySelector("a[href^='javascript']")).toBeNull();
  });

  it("says how to connect a channel when there is none", async () => {
    mount(listData({ channels: [], history: [] }));
    expect(await screen.findByText("هنوز کانالی متصل نیست")).toBeTruthy();
    expect(screen.getByText("@shop_bot")).toBeTruthy();
    expect(screen.queryByRole("form", { name: "پست جدید در کانال" })).toBeNull();
  });

  it("shows an error with a retry when the page cannot load", async () => {
    get.mockRejectedValue(new Error("خطای سرور"));
    render(<ChannelsPage />);
    expect(await screen.findByText("بارگذاری انجام نشد")).toBeTruthy();
    expect(screen.getByRole("button", { name: "تلاش دوباره" })).toBeTruthy();
  });
});

describe("channel row menu", () => {
  it("rechecks a channel, and an unapproved one reads as an approval", async () => {
    mount(listData({ channels: [channel({ status: "pending", status_label: "منتظر تأیید" })] }));
    const ui = userEvent.setup();
    await openRowMenu(ui, "عملیات کانال کانال فروش");
    await ui.click(await screen.findByRole("menuitem", { name: "تأیید و بررسی دسترسی" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/shop-channels/4/recheck", {}));
  });

  it("switches to the other button mode with the mode value", async () => {
    mount();
    const ui = userEvent.setup();
    await openRowMenu(ui, "عملیات کانال کانال فروش");
    await ui.click(await screen.findByRole("menuitem", { name: "حالت دکمه: آمار دقیق لمس" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/shop-channels/4/mode", { button_mode: "tap" }));
  });

  it("removes a channel only after asking what will happen", async () => {
    mount();
    const ui = userEvent.setup();
    await openRowMenu(ui, "عملیات کانال کانال فروش");
    await ui.click(await screen.findByRole("menuitem", { name: "حذف کانال" }));
    await waitFor(() => expect(ask).toHaveBeenCalledTimes(1));
    expect(ask.mock.calls[0][1]).toMatchObject({ confirmLabel: "حذف کانال", tone: "danger" });
    expect(String((ask.mock.calls[0][1] as { description: string }).description)).toContain("ربات از آن خارج می‌شود");
    await waitFor(() => expect(action).toHaveBeenCalledWith("/shop-channels/4/remove", {}));
  });

  it("does not remove when the question is declined", async () => {
    ask.mockResolvedValue(false);
    mount();
    const ui = userEvent.setup();
    await openRowMenu(ui, "عملیات کانال کانال فروش");
    await ui.click(await screen.findByRole("menuitem", { name: "حذف کانال" }));
    await waitFor(() => expect(ask).toHaveBeenCalled());
    expect(action).not.toHaveBeenCalled();
  });

  it("opens the channel's page for the details and for the automatic buttons", async () => {
    mount();
    const ui = userEvent.setup();
    await openRowMenu(ui, "عملیات کانال کانال فروش");
    await ui.click(await screen.findByRole("menuitem", { name: "دکمهٔ خودکار" }));
    expect(assign).toHaveBeenCalledWith("/shop-channels/4#channel-auto");
  });
});

describe("publishing a post", () => {
  async function fill(ui: ReturnType<typeof userEvent.setup>, text: string) {
    await ui.type(await screen.findByRole("textbox", { name: /^متن پست/ }), text);
  }

  it("keeps the send off until there is text, then asks and posts channel, text, token and buttons", async () => {
    action.mockResolvedValue({ ok: true, message: "پست منتشر شد", location: "/shop-channels/posts/30?ok=x" });
    mount();
    const ui = userEvent.setup();
    const send = await screen.findByRole("button", { name: "انتشار پست" });
    expect(send.hasAttribute("disabled") || send.getAttribute("aria-disabled") === "true").toBe(true);
    await fill(ui, "سلام");
    await ui.click(screen.getByRole("button", { name: "افزودن دکمه" }));
    await ui.type(screen.getByRole("textbox", { name: "متن دکمهٔ ۱" }), "خرید");
    await ui.click(screen.getByRole("button", { name: "انتشار پست" }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    expect(ask).toHaveBeenCalledTimes(1);
    const [path] = action.mock.calls[0];
    expect(path).toBe("/shop-channels/publish");
    const form = sent();
    expect(form.get("channel_id")).toBe("4");
    expect(form.get("text")).toBe("سلام");
    expect(form.get("request_token")).toBe(TOKEN);
    expect(form.getAll("btn_label")).toEqual(["خرید"]);
    expect(form.has("schedule")).toBe(false);
    // The post's own page opens, without the message in its address (it is shown once from the stash).
    await waitFor(() => expect(assign).toHaveBeenCalledWith("/shop-channels/posts/30"));
  });

  it("posts a schedule when the switch is on, and says so on the button", async () => {
    mount();
    const ui = userEvent.setup();
    await fill(ui, "برای فردا");
    await ui.click(screen.getByRole("switch", { name: /ارسال در زمان مشخص/ }));
    await ui.type(screen.getByRole("textbox", { name: "ساعت" }), "09:30");
    await ui.click(screen.getByRole("button", { name: "زمان‌بندی پست" }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    const form = sent();
    expect(form.get("schedule")).toBe("1");
    expect(form.get("send_time")).toBe("09:30");
  });

  it("sends nothing when the confirmation is declined, and stays on the page after a refusal", async () => {
    ask.mockResolvedValue(false);
    mount();
    const ui = userEvent.setup();
    await fill(ui, "سلام");
    await ui.click(screen.getByRole("button", { name: "انتشار پست" }));
    await waitFor(() => expect(ask).toHaveBeenCalled());
    expect(action).not.toHaveBeenCalled();
    ask.mockResolvedValue(true);
    action.mockResolvedValue({ ok: false, message: "کانال را انتخاب کنید" });
    await ui.click(screen.getByRole("button", { name: "انتشار پست" }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    expect(assign).not.toHaveBeenCalled();
  });

  it("offers only channels the bot can post in", async () => {
    mount(listData({ channels: [channel({ id: 4 }), channel({ id: 5, title: "کانال بسته", can_post: false }), channel({ id: 6, title: "منتظر", status: "pending" })] }));
    const form = await screen.findByRole("form", { name: "پست جدید در کانال" });
    await userEvent.setup().click(within(form).getAllByRole("button")[0]);
    expect(await screen.findByRole("option", { name: "کانال فروش" })).toBeTruthy();
    expect(screen.queryByRole("option", { name: "کانال بسته" })).toBeNull();
    expect(screen.queryByRole("option", { name: "منتظر" })).toBeNull();
  });
});

describe("buttons for an existing post", () => {
  it("opens from the header menu and posts the link with the rows", async () => {
    action.mockResolvedValue({ ok: true, message: "دکمه‌ها قرار گرفتند", location: "/shop-channels/posts/21?ok=x" });
    mount();
    const ui = userEvent.setup();
    await ui.click(await screen.findByRole("button", { name: "گزینه‌های بیشتر کانال‌ها" }));
    await ui.click(await screen.findByRole("menuitem", { name: "دکمه برای پست موجود" }));
    const dialog = await screen.findByRole("dialog");
    const submit = within(dialog).getByRole("button", { name: "قرار دادن دکمه‌ها" });
    expect(submit.hasAttribute("disabled") || submit.getAttribute("aria-disabled") === "true").toBe(true);
    await ui.type(within(dialog).getByRole("textbox", { name: "لینک پست در کانال" }), " https://t.me/sale_channel/77 ");
    await ui.click(within(dialog).getByRole("button", { name: "افزودن دکمه" }));
    await ui.type(within(dialog).getByRole("textbox", { name: "متن دکمهٔ ۱" }), "خرید");
    await ui.click(submit);
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    expect(action.mock.calls[0][0]).toBe("/shop-channels/attach");
    expect(sent().get("post_link")).toBe("https://t.me/sale_channel/77");
    expect(sent().getAll("btn_target")).toEqual(["shop"]);
    await waitFor(() => expect(assign).toHaveBeenCalledWith("/shop-channels/posts/21"));
  });

  it("links to the group messages only with a same-site address", async () => {
    mount(listData({ group_message_href: "https://evil.example/x" }));
    await userEvent.setup().click(await screen.findByRole("button", { name: "گزینه‌های بیشتر کانال‌ها" }));
    expect(screen.queryByRole("menuitem", { name: "پیام گروهی" })).toBeNull();
  });

  it("follows the group-message link the server gives", async () => {
    mount();
    const ui = userEvent.setup();
    await ui.click(await screen.findByRole("button", { name: "گزینه‌های بیشتر کانال‌ها" }));
    await ui.click(await screen.findByRole("menuitem", { name: "پیام گروهی" }));
    expect(assign).toHaveBeenCalledWith("/shop-broadcast");
  });
});

describe("post history menu", () => {
  it("cancels a scheduled post after asking and forgets a finished one after asking", async () => {
    mount(listData({ history: [post({ id: 31, status: "scheduled", status_label: "زمان‌بندی‌شده", scheduled_for: "۵ آذر، ساعت ۰۹:۳۰", message_id: null, link: "" }), post({ id: 32 })] }));
    const ui = userEvent.setup();
    await openRowMenu(ui, "عملیات پست ۳۱");
    expect(screen.queryByRole("menuitem", { name: "حذف از تاریخچه" })).toBeNull();
    await ui.click(await screen.findByRole("menuitem", { name: "لغو انتشار" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/shop-channels/posts/31/cancel", {}));
    expect(ask).toHaveBeenCalledTimes(1);
    await openRowMenu(ui, "عملیات پست ۳۲");
    await ui.click(await screen.findByRole("menuitem", { name: "حذف از تاریخچه" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/shop-channels/posts/32/forget", {}));
    expect(ask).toHaveBeenCalledTimes(2);
  });

  it("offers no forget while a post is being sent", async () => {
    mount(listData({ history: [post({ id: 33, status: "sending", status_label: "در حال ارسال" })] }));
    const ui = userEvent.setup();
    await openRowMenu(ui, "عملیات پست ۳۳");
    expect(await screen.findByRole("menuitem", { name: "جزئیات" })).toBeTruthy();
    expect(screen.queryByRole("menuitem", { name: "حذف از تاریخچه" })).toBeNull();
    expect(screen.queryByRole("menuitem", { name: "لغو انتشار" })).toBeNull();
  });
});
