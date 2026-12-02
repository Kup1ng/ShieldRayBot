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

import { ChannelDetailPage } from "./ChannelDetailPage";
import { PostDetailPage } from "./PostDetailPage";
import { channel, detailData, postData } from "./testData";

const HOSTILE = "<img src=x onerror=alert(1)>";
const assign = vi.fn();

function visit(pathname: string, hash = "") {
  vi.stubGlobal("location", { pathname, search: "", hash, assign });
}

beforeEach(() => {
  get.mockReset();
  action.mockReset();
  ask.mockReset();
  assign.mockReset();
  ask.mockResolvedValue(true);
  action.mockResolvedValue({ ok: true, message: "انجام شد" });
});

afterEach(() => {
  cleanup();
  toast.clear();
  vi.unstubAllGlobals();
});

function mount(node: React.ReactNode) {
  return render(
    <>
      <AppToastProvider />
      {node}
    </>,
  );
}

function sent(call = 0): FormData {
  return action.mock.calls[call][1] as FormData;
}

describe("channel page", () => {
  beforeEach(() => visit("/shop-channels/4"));

  it("reads this channel's endpoint from the address and shows its state", async () => {
    get.mockResolvedValue(detailData());
    mount(<ChannelDetailPage />);
    expect(await screen.findByText("می‌تواند پست بگذارد")).toBeTruthy();
    expect(get).toHaveBeenCalledWith("/api/panel/shop-channels/4");
    expect(screen.getByRole("grid", { name: "پست‌های این کانال" })).toBeTruthy();
    expect(screen.queryByRole("columnheader", { name: "کانال" })).toBeNull();
  });

  it("rechecks the rights and reloads", async () => {
    get.mockResolvedValue(detailData({ channel: channel({ status: "pending", status_label: "منتظر تأیید" }) }));
    mount(<ChannelDetailPage />);
    expect(await screen.findByText(/منتظر تأیید است/)).toBeTruthy();
    await userEvent.setup().click(screen.getByRole("button", { name: "بررسی دوباره" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/shop-channels/4/recheck", {}));
    await waitFor(() => expect(get.mock.calls.length).toBeGreaterThan(1));
  });

  it("saves the button mode only once it differs from the saved one", async () => {
    get.mockResolvedValue(detailData());
    mount(<ChannelDetailPage />);
    const form = await screen.findByRole("form", { name: "حالت دکمه‌ها" });
    const save = within(form).getByRole("button", { name: "ذخیرهٔ حالت" });
    expect(save.hasAttribute("disabled") || save.getAttribute("aria-disabled") === "true").toBe(true);
    const ui = userEvent.setup();
    await ui.click(within(form).getAllByRole("button")[0]);
    await ui.click(await screen.findByRole("option", { name: "آمار دقیق لمس" }));
    await ui.click(within(form).getByRole("button", { name: "ذخیرهٔ حالت" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/shop-channels/4/mode", { button_mode: "tap" }));
  });

  it("saves the automatic buttons with the switch, and keeps the rows when it is off", async () => {
    get.mockResolvedValue(detailData({ channel: channel({ auto_enabled: true, auto_count: 1 }) }));
    mount(<ChannelDetailPage />);
    const form = await screen.findByRole("form", { name: "دکمهٔ خودکار" });
    const ui = userEvent.setup();
    expect((within(form).getByRole("textbox", { name: "متن دکمهٔ ۱" }) as HTMLInputElement).value).toBe("خرید");
    await ui.click(within(form).getByRole("button", { name: "ذخیرهٔ دکمهٔ خودکار" }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    expect(action.mock.calls[0][0]).toBe("/shop-channels/4/auto");
    expect(sent().get("auto_enabled")).toBe("1");
    await ui.click(within(form).getByRole("switch"));
    await ui.click(within(form).getByRole("button", { name: "ذخیرهٔ دکمهٔ خودکار" }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(2));
    expect(sent(1).has("auto_enabled")).toBe(false);
    expect(sent(1).getAll("btn_label")).toEqual(["خرید"]);
  });

  it("removes the channel after asking, then goes back to the list with the message carried over", async () => {
    get.mockResolvedValue(detailData());
    action.mockResolvedValue({ ok: true, message: "کانال حذف شد", location: "/shop-channels?ok=x" });
    mount(<ChannelDetailPage />);
    const ui = userEvent.setup();
    await ui.click(await screen.findByRole("button", { name: "گزینه‌های بیشتر کانال" }));
    await ui.click(await screen.findByRole("menuitem", { name: "حذف کانال" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/shop-channels/4/remove", {}));
    expect(ask).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(assign).toHaveBeenCalledWith("/shop-channels"));
  });

  it("does not remove when the question is declined", async () => {
    ask.mockResolvedValue(false);
    get.mockResolvedValue(detailData());
    mount(<ChannelDetailPage />);
    const ui = userEvent.setup();
    await ui.click(await screen.findByRole("button", { name: "گزینه‌های بیشتر کانال" }));
    await ui.click(await screen.findByRole("menuitem", { name: "حذف کانال" }));
    await waitFor(() => expect(ask).toHaveBeenCalled());
    expect(action).not.toHaveBeenCalled();
  });

  it("shows a hostile title as text and a failed load with a retry", async () => {
    get.mockResolvedValueOnce(detailData({ channel: channel({ title: HOSTILE }) }));
    const { container } = mount(<ChannelDetailPage />);
    expect((await screen.findAllByText(HOSTILE)).length).toBeGreaterThan(0);
    expect(container.querySelector("img[onerror]")).toBeNull();
    cleanup();
    get.mockRejectedValue(new Error("x"));
    mount(<ChannelDetailPage />);
    expect(await screen.findByRole("button", { name: "تلاش دوباره" })).toBeTruthy();
  });
});

describe("post page", () => {
  beforeEach(() => visit("/shop-channels/posts/21"));

  it("shows the text as plain text, the figures and the buttons, reading the endpoint of its address", async () => {
    get.mockResolvedValue(postData({ text: HOSTILE }));
    const { container } = mount(<PostDetailPage />);
    expect(await screen.findByText(HOSTILE)).toBeTruthy();
    expect(container.querySelector("img[onerror]")).toBeNull();
    expect(get).toHaveBeenCalledWith("/api/panel/shop-channels/posts/21");
    expect(screen.getByText("بازدیدکننده").parentElement?.textContent).toContain("۱۲");
    expect(screen.getByText("لمس دکمه").parentElement?.textContent).toContain("۴۰");
  });

  it("saves the buttons, and refuses to save none", async () => {
    get.mockResolvedValue(postData());
    mount(<PostDetailPage />);
    const ui = userEvent.setup();
    const save = await screen.findByRole("button", { name: "ذخیرهٔ دکمه‌ها" });
    await ui.type(screen.getByRole("textbox", { name: "متن دکمهٔ ۱" }), " ۲");
    await ui.click(save);
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    expect(action.mock.calls[0][0]).toBe("/shop-channels/posts/21/buttons");
    expect(sent().getAll("btn_label")).toEqual(["خرید ۲"]);
    await ui.click(screen.getByRole("button", { name: "عملیات دکمهٔ ۱" }));
    await ui.click(await screen.findByRole("menuitem", { name: "حذف دکمه" }));
    const empty = screen.getByRole("button", { name: "ذخیرهٔ دکمه‌ها" });
    expect(empty.hasAttribute("disabled") || empty.getAttribute("aria-disabled") === "true").toBe(true);
  });

  it("clears every button only after asking", async () => {
    get.mockResolvedValue(postData());
    mount(<PostDetailPage />);
    const ui = userEvent.setup();
    await ui.click(await screen.findByRole("button", { name: "برداشتن همهٔ دکمه‌ها" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/shop-channels/posts/21/clear", {}));
    expect(ask).toHaveBeenCalledTimes(1);
  });

  it("only lists the buttons when the post cannot be edited", async () => {
    get.mockResolvedValue(postData({ can_edit_buttons: false, can_clear_buttons: false }));
    mount(<PostDetailPage />);
    const list = await screen.findByRole("list", { name: "دکمه‌های پست" });
    expect(within(list).getByText("خرید")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "ذخیرهٔ دکمه‌ها" })).toBeNull();
  });

  it("cancels a scheduled post after asking, and offers no forget for it", async () => {
    get.mockResolvedValue(postData({ status: "scheduled", status_label: "زمان‌بندی‌شده", scheduled_for: "۵ آذر، ساعت ۰۹:۳۰", can_cancel: true, can_edit_buttons: false, can_clear_buttons: false, message_id: null, link: "" }));
    mount(<PostDetailPage />);
    const ui = userEvent.setup();
    await ui.click(await screen.findByRole("button", { name: "گزینه‌های بیشتر پست" }));
    expect(screen.queryByRole("menuitem", { name: "حذف از تاریخچه" })).toBeNull();
    await ui.click(await screen.findByRole("menuitem", { name: "لغو انتشار" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/shop-channels/posts/21/cancel", {}));
    expect(ask).toHaveBeenCalledTimes(1);
  });

  it("forgets a finished post after asking, then returns to the list", async () => {
    get.mockResolvedValue(postData());
    action.mockResolvedValue({ ok: true, message: "حذف شد", location: "/shop-channels?ok=x" });
    mount(<PostDetailPage />);
    const ui = userEvent.setup();
    await ui.click(await screen.findByRole("button", { name: "گزینه‌های بیشتر پست" }));
    await ui.click(await screen.findByRole("menuitem", { name: "حذف از تاریخچه" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/shop-channels/posts/21/forget", {}));
    expect(String((ask.mock.calls[0][1] as { description: string }).description)).toContain("پست در کانال همان‌طور می‌ماند");
    await waitFor(() => expect(assign).toHaveBeenCalledWith("/shop-channels"));
  });

  it("shows the server's fixed reason for a failed post and opens only a safe Telegram link", async () => {
    get.mockResolvedValue(postData({ status: "failed", status_label: "ناموفق", error_message: "تلگرام پست را نپذیرفت", link: "javascript:alert(1)" }));
    mount(<PostDetailPage />);
    expect(await screen.findByText("تلگرام پست را نپذیرفت")).toBeTruthy();
    await userEvent.setup().click(screen.getByRole("button", { name: "گزینه‌های بیشتر پست" }));
    expect(screen.queryByRole("menuitem", { name: "باز کردن در تلگرام" })).toBeNull();
  });
});
