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

import { PanelError } from "../../../core/api";
import type { GroupMessageData } from "./types";
import { BroadcastPage } from "../BroadcastPage";
import { ShopBroadcastPage } from "../ShopBroadcastPage";
import { historyRow, pageData, TOKEN } from "./testData";

const SHOP_PATH = "/api/panel/shop-broadcast";
const OWNER_PATH = "/api/panel/broadcast";
const assign = vi.fn();

type CountAnswer = (query: URLSearchParams) => { count: number; label: string };

/** Serve the page data and answer the live count (a function may throw a PanelError for a refused audience). */
function serve(data: GroupMessageData, count: CountAnswer = () => ({ count: 12, label: "همهٔ مشتریان" })) {
  get.mockImplementation(async (path: string) => {
    if (path.includes("/audience?")) return count(new URLSearchParams(path.split("?")[1]));
    return data;
  });
}

beforeEach(() => {
  get.mockReset();
  action.mockReset();
  ask.mockReset();
  assign.mockReset();
  ask.mockResolvedValue(true);
  action.mockResolvedValue({ ok: true, message: "" });
  vi.stubGlobal("location", { ...window.location, assign });
});

afterEach(() => {
  cleanup();
  toast.clear();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function mount(page: "shop" | "owner" = "shop") {
  return render(
    <>
      <AppToastProvider />
      {page === "shop" ? <ShopBroadcastPage /> : <BroadcastPage />}
    </>,
  );
}

const SLOW = { timeout: 2500 };

/** The live count line (the only status region the page draws). */
async function countLine(pattern: RegExp) {
  return screen.findByText((_, node) => node?.getAttribute("role") === "status" && pattern.test(node.textContent ?? ""), {}, SLOW);
}

async function openRowMenu(user: ReturnType<typeof userEvent.setup>, id: string) {
  await user.click(await screen.findByRole("button", { name: `عملیات پیام ${id}` }));
}

async function typeText(user: ReturnType<typeof userEvent.setup>, text: string) {
  await user.type(await screen.findByRole("textbox", { name: /^متن پیام/ }), text);
}

function sentForm(call = 0): FormData {
  return action.mock.calls[call]![1] as FormData;
}

describe("the page reads its own tenant's endpoint", () => {
  it("loads a shop's data and history from the shop's endpoint", async () => {
    serve(pageData());
    mount();
    expect(await screen.findByText("سلام به همه")).toBeTruthy();
    expect(get).toHaveBeenCalledWith(SHOP_PATH);
  });

  it("loads the owner's data from the owner's endpoint and offers the service notice there only", async () => {
    serve(pageData({ is_platform: true, page_path: "/broadcast", notice_allowed: true, recipient_limit: null }));
    mount("owner");
    expect(await screen.findByRole("switch", { name: /اطلاع‌رسانی خدماتی/ })).toBeTruthy();
    expect(get).toHaveBeenCalledWith(OWNER_PATH);
    cleanup();
    serve(pageData());
    mount();
    await screen.findByText("سلام به همه");
    expect(screen.queryByRole("switch", { name: /اطلاع‌رسانی خدماتی/ })).toBeNull();
  });
});

describe("audience and live count", () => {
  it("shows how many people the audience reaches, capped at a shop's limit", async () => {
    serve(pageData({ recipient_limit: 5000 }), () => ({ count: 8000, label: "همهٔ مشتریان" }));
    mount();
    expect(await countLine(/به ۵٬۰۰۰ نفر می‌رسد/)).toBeTruthy();
    expect(get).toHaveBeenCalledWith("/shop-broadcast/audience?segment=all");
    expect(screen.getByText(/حداکثر به ۵٬۰۰۰ نفر ارسال می‌شود/)).toBeTruthy();
  });

  it("asks again, after a pause, with the days of the card chosen and the days typed", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    await countLine(/به ۱۲ نفر/);
    await user.click(screen.getByRole("radio", { name: "سرویس" }));
    await user.click(await screen.findByRole("radio", { name: /نزدیک انقضا/ }));
    await waitFor(() => expect(get).toHaveBeenCalledWith("/shop-broadcast/audience?segment=expiring&days=3"), SLOW);
    const days = screen.getByRole("textbox", { name: "تعداد روز" });
    await user.clear(days);
    await user.type(days, "10");
    await waitFor(() => expect(get).toHaveBeenCalledWith("/shop-broadcast/audience?segment=expiring&days=10"), SLOW);
    // Typing "1" then "0" is one request after the pause, not one per key.
    expect(get.mock.calls.some(([path]) => path === "/shop-broadcast/audience?segment=expiring&days=1")).toBe(false);
  });

  it("shows the server's refusal inline and does not offer a send for that audience", async () => {
    const user = userEvent.setup();
    serve(pageData(), (query) => {
      if (query.get("days") === "999") throw new PanelError("تعداد روز باید بین ۱ و ۳۶۵ باشد", 400);
      return { count: 4, label: "نزدیک انقضا" };
    });
    mount();
    await user.click(await screen.findByRole("radio", { name: "سرویس" }));
    await user.click(await screen.findByRole("radio", { name: /نزدیک انقضا/ }));
    const days = await screen.findByRole("textbox", { name: "تعداد روز" });
    await user.clear(days);
    await user.type(days, "999");
    expect(await countLine(/تعداد روز باید بین ۱ و ۳۶۵ باشد/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "تلاش دوباره" })).toBeNull();
    await typeText(user, "سلام");
    expect((screen.getByRole("button", { name: /ارسال پیام/ }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("lets a lost connection be retried", async () => {
    const user = userEvent.setup();
    let calls = 0;
    serve(pageData(), () => {
      calls += 1;
      if (calls === 1) throw new PanelError("ارتباط با سرور برقرار نشد؛ دوباره تلاش کنید.", 0);
      return { count: 3, label: "" };
    });
    mount();
    await user.click(await screen.findByRole("button", { name: "تلاش دوباره" }));
    expect(await countLine(/به ۳ نفر می‌رسد/)).toBeTruthy();
  });
});

describe("sending", () => {
  it("asks with the recipient count and posts the text, the key and the audience as one form", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    await typeText(user, "تخفیف ویژه");
    await countLine(/به ۱۲ نفر/);
    await user.click(screen.getByRole("button", { name: /ارسال پیام به ۱۲ نفر/ }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    expect(ask).toHaveBeenCalledWith("ارسال پیام گروهی", expect.objectContaining({ description: expect.stringContaining("۱۲ نفر") }));
    expect(action.mock.calls[0]![0]).toBe("/shop-broadcast");
    expect(Object.fromEntries(sentForm().entries())).toEqual({ text: "تخفیف ویژه", request_token: TOKEN, segment: "all" });
  });

  it("sends nothing when the confirmation is declined", async () => {
    const user = userEvent.setup();
    ask.mockResolvedValue(false);
    serve(pageData());
    mount();
    await typeText(user, "سلام");
    await countLine(/به ۱۲ نفر/);
    await user.click(screen.getByRole("button", { name: /ارسال پیام به/ }));
    await waitFor(() => expect(ask).toHaveBeenCalled());
    expect(action).not.toHaveBeenCalled();
  });

  it("keeps the same key after a refused send and takes a new one after an accepted send", async () => {
    const user = userEvent.setup();
    serve(pageData());
    action.mockResolvedValueOnce({ ok: false, message: "ربات فروشگاه فعال نیست" });
    mount();
    await typeText(user, "یک");
    await countLine(/به ۱۲ نفر/);
    await user.click(screen.getByRole("button", { name: /ارسال پیام به/ }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    await waitFor(() => expect((screen.getByRole("button", { name: /ارسال پیام به/ }) as HTMLButtonElement).disabled).toBe(false));
    await user.click(screen.getByRole("button", { name: /ارسال پیام به/ }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(2));
    expect(sentForm(0).get("request_token")).toBe(TOKEN);
    expect(sentForm(1).get("request_token")).toBe(TOKEN);
    // The second post was accepted: the text is cleared and the next message gets its own key.
    const box = screen.getByRole("textbox", { name: /^متن پیام/ }) as HTMLTextAreaElement;
    await waitFor(() => expect(box.value).toBe(""));
    await user.type(box, "دو");
    await waitFor(() => expect((screen.getByRole("button", { name: /ارسال پیام به/ }) as HTMLButtonElement).disabled).toBe(false));
    await user.click(screen.getByRole("button", { name: /ارسال پیام به/ }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(3));
    expect(sentForm(2).get("request_token")).toMatch(/^[0-9a-f]{32}$/);
    expect(sentForm(2).get("request_token")).not.toBe(TOKEN);
  });

  it("limits the text to what the server accepts and counts it", async () => {
    const user = userEvent.setup();
    serve(pageData({ max_text: 1234 }));
    mount();
    const box = await screen.findByRole("textbox", { name: /^متن پیام/ });
    expect(box.getAttribute("maxlength")).toBe("1234");
    await user.type(box, "سلام");
    expect(screen.getByText((_, node) => node?.getAttribute("slot") === "description" && /^۴ از ۱٬۲۳۴ نویسه/.test(node.textContent ?? ""))).toBeTruthy();
  });

  it("sends the service-notice flag when the owner switches it on", async () => {
    const user = userEvent.setup();
    serve(pageData({ is_platform: true, page_path: "/broadcast", notice_allowed: true, recipient_limit: null }));
    mount("owner");
    await user.click(await screen.findByRole("switch", { name: /اطلاع‌رسانی خدماتی/ }));
    await typeText(user, "اطلاعیه");
    await waitFor(() => expect(get).toHaveBeenCalledWith("/broadcast/audience?segment=all&notice=1"), SLOW);
    await countLine(/به ۱۲ نفر/);
    await user.click(screen.getByRole("button", { name: /ارسال پیام به/ }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    expect(action.mock.calls[0]![0]).toBe("/broadcast");
    expect(sentForm().get("notice")).toBe("1");
  });
});

describe("buttons", () => {
  it("adds a button that points at the first screen, previews it and posts it with the message", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    await user.click(await screen.findByRole("button", { name: "افزودن دکمه" }));
    const preview = screen.getByRole("group", { name: "پیش‌نمایش پیام در تلگرام" });
    expect(within(preview).getByText("خرید سرویس")).toBeTruthy();
    await user.type(screen.getByRole("textbox", { name: "متن دکمهٔ ۱" }), "تمدید");
    expect(within(preview).getByText("تمدید")).toBeTruthy();
    await typeText(user, "سلام");
    await countLine(/به ۱۲ نفر/);
    await user.click(screen.getByRole("button", { name: /ارسال پیام به/ }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    expect(sentForm().getAll("btn_target")).toEqual(["shop"]);
    expect(sentForm().getAll("btn_label")).toEqual(["تمدید"]);
    expect(sentForm().getAll("btn_url")).toEqual([""]);
    // After an accepted send the draft is empty again.
    await waitFor(() => expect(screen.queryByRole("textbox", { name: "متن دکمهٔ ۱" })).toBeNull());
  });

  it("asks for a link only on a link button and stops adding at the limit", async () => {
    const user = userEvent.setup();
    serve(pageData({ button_max: 2 }));
    mount();
    const add = await screen.findByRole("button", { name: "افزودن دکمه" });
    await user.click(add);
    expect(screen.queryByRole("textbox", { name: /نشانی لینک/ })).toBeNull();
    await user.click(screen.getByRole("button", { name: /مقصد دکمهٔ ۱/ }));
    await user.click(await screen.findByRole("option", { name: "لینک" }));
    expect(await screen.findByRole("textbox", { name: "نشانی لینک دکمهٔ ۱" })).toBeTruthy();
    await user.click(add);
    expect((add as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText((_, node) => node?.tagName === "SPAN" && node.textContent === "۲ از ۲ دکمه")).toBeTruthy();
  });

  it("loads a saved set into the rows from its chip", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    await user.click(await screen.findByRole("button", { name: "تمدید و پشتیبانی" }));
    expect(screen.getByRole("textbox", { name: "متن دکمهٔ ۱" })).toHaveProperty("value", "تمدید");
    expect(screen.getByRole("textbox", { name: "متن دکمهٔ ۲" })).toHaveProperty("value", "");
    const preview = screen.getByRole("group", { name: "پیش‌نمایش پیام در تلگرام" });
    expect(within(preview).getByText("تمدید")).toBeTruthy();
    expect(within(preview).getByText("کیف پول")).toBeTruthy();
  });

  it("shows hostile message text as text in the preview", async () => {
    const user = userEvent.setup();
    const hostile = '<img src=x onerror="alert(1)">';
    serve(pageData());
    const { container } = mount();
    await typeText(user, hostile);
    const preview = screen.getByRole("group", { name: "پیش‌نمایش پیام در تلگرام" });
    expect(within(preview).getByText(hostile)).toBeTruthy();
    expect(container.querySelector("img")).toBeNull();
  });

  it("keeps the preview's line breaks", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    await typeText(user, "یک{Enter}دو");
    const preview = screen.getByRole("group", { name: "پیش‌نمایش پیام در تلگرام" });
    expect(within(preview).getByText((_, node) => node?.textContent === "یک\nدو" && node.className.includes("whitespace-pre-wrap"))).toBeTruthy();
  });
});

describe("saved button sets", () => {
  async function openPresets(user: ReturnType<typeof userEvent.setup>) {
    await user.click(await screen.findByRole("button", { name: "گزینه‌های بیشتر پیام گروهی" }));
    await user.click(await screen.findByRole("menuitem", { name: "قالب‌های دکمه" }));
    return screen.findByRole("dialog");
  }

  it("saves the buttons being edited under a name", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    await user.click(await screen.findByRole("button", { name: "افزودن دکمه" }));
    await user.type(screen.getByRole("textbox", { name: "متن دکمهٔ ۱" }), "تمدید");
    const dialog = await openPresets(user);
    await user.type(within(dialog).getByRole("textbox", { name: "نام قالب" }), "  قالب من ");
    await user.click(within(dialog).getByRole("button", { name: "ذخیرهٔ قالب" }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    expect(action.mock.calls[0]![0]).toBe("/message-buttons/presets");
    const form = sentForm();
    expect(form.get("name")).toBe("قالب من");
    expect(form.getAll("btn_target")).toEqual(["shop"]);
    expect(form.getAll("btn_label")).toEqual(["تمدید"]);
  });

  it("does not offer to save without a button or a name", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    const dialog = await openPresets(user);
    await user.type(within(dialog).getByRole("textbox", { name: "نام قالب" }), "قالب");
    expect((within(dialog).getByRole("button", { name: "ذخیرهٔ قالب" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("stops at the limit unless the name replaces a saved set", async () => {
    const user = userEvent.setup();
    serve(pageData({ button_preset_limit: 1 }));
    mount();
    await user.click(await screen.findByRole("button", { name: "افزودن دکمه" }));
    const dialog = await openPresets(user);
    const name = within(dialog).getByRole("textbox", { name: "نام قالب" });
    await user.type(name, "تازه");
    expect((within(dialog).getByRole("button", { name: "ذخیرهٔ قالب" }) as HTMLButtonElement).disabled).toBe(true);
    await user.clear(name);
    await user.type(name, "تمدید و پشتیبانی");
    expect((within(dialog).getByRole("button", { name: "ذخیرهٔ قالب" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("asks before deleting a saved set", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    const dialog = await openPresets(user);
    await user.click(within(dialog).getByRole("button", { name: "عملیات قالب تمدید و پشتیبانی" }));
    await user.click(await screen.findByRole("menuitem", { name: "حذف قالب" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/message-buttons/presets/3/delete", {}));
    expect(ask).toHaveBeenCalledWith("حذف قالب دکمه", expect.objectContaining({ tone: "danger" }));
  });
});

describe("page menu", () => {
  it("links to the campaigns page only when the server offers it", async () => {
    const user = userEvent.setup();
    serve(pageData({ campaigns_href: "/campaigns" }));
    mount();
    await user.click(await screen.findByRole("button", { name: "گزینه‌های بیشتر پیام گروهی" }));
    await user.click(await screen.findByRole("menuitem", { name: "کمپین‌ها" }));
    expect(assign).toHaveBeenCalledWith("/campaigns");
    cleanup();
    serve(pageData());
    mount();
    await user.click(await screen.findByRole("button", { name: "گزینه‌های بیشتر پیام گروهی" }));
    expect(screen.queryByRole("menuitem", { name: "کمپین‌ها" })).toBeNull();
  });

  it("does not follow an address that leaves the site", async () => {
    const user = userEvent.setup();
    serve(pageData({ campaigns_href: "//evil.example/campaigns" }));
    mount();
    await user.click(await screen.findByRole("button", { name: "گزینه‌های بیشتر پیام گروهی" }));
    await user.click(await screen.findByRole("menuitem", { name: "کمپین‌ها" }));
    expect(assign).not.toHaveBeenCalled();
  });
});

describe("history", () => {
  it("asks before deleting a finished send", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    await openRowMenu(user, "۵");
    await user.click(await screen.findByRole("menuitem", { name: /حذف/ }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/shop-broadcast/history/5/delete", {}));
    expect(ask).toHaveBeenCalledWith("تأیید حذف", expect.objectContaining({ description: "این رکورد حذف شود؟", tone: "danger" }));
  });

  it("does not delete when the confirmation is declined", async () => {
    const user = userEvent.setup();
    ask.mockResolvedValue(false);
    serve(pageData());
    mount();
    await openRowMenu(user, "۵");
    await user.click(await screen.findByRole("menuitem", { name: /حذف/ }));
    await waitFor(() => expect(ask).toHaveBeenCalled());
    expect(action).not.toHaveBeenCalled();
  });

  it("offers stop, not delete, for a running send and says sent messages stay sent", async () => {
    const user = userEvent.setup();
    serve(pageData({ history: [historyRow({ id: 8, status: "running", status_label: "در حال ارسال", is_active: true })] }));
    mount();
    await openRowMenu(user, "۸");
    expect(screen.queryByRole("menuitem", { name: /حذف/ })).toBeNull();
    await user.click(await screen.findByRole("menuitem", { name: /توقف/ }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/shop-broadcast/history/8/cancel", {}));
    const [, options] = ask.mock.calls[0] as [string, { description: string }];
    expect(options.description).toContain("پیام‌های فرستاده‌شده برنمی‌گردند");
  });

  it("asks before clearing the whole history", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    await user.click(await screen.findByRole("button", { name: /پاک کردن تاریخچه/ }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/shop-broadcast/history/clear", {}));
    expect(ask).toHaveBeenCalledWith("پاک کردن تاریخچه", expect.objectContaining({ tone: "danger" }));
  });

  it("shows hostile message text and names as text and marks a message that has buttons", async () => {
    const hostile = '<img src=x onerror="alert(1)">';
    serve(pageData({ history: [historyRow({ text_snippet: hostile, created_by: "<b>x</b>", has_buttons: true })] }));
    const { container } = mount();
    const cell = await screen.findByText((_, node) => node?.textContent === hostile && node.tagName === "SPAN");
    expect(within(cell).queryByRole("img")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(screen.getByText("<b>x</b>")).toBeTruthy();
    expect(screen.getByText("با دکمه")).toBeTruthy();
  });

  it("shows an ellipsis for a cut message and the failed and unknown counts", async () => {
    serve(pageData({ history: [historyRow({ text_truncated: true, fail_count: 2, review_count: 3 })] }));
    mount();
    expect(await screen.findByText("سلام به همه…")).toBeTruthy();
    expect(screen.getByText(/ناموفق ۲.*نامشخص ۳/)).toBeTruthy();
  });

  it("refreshes a running send on a timer and stops once nothing is active", async () => {
    const timers = new Map<number, () => void>();
    let nextId = 1;
    vi.spyOn(window, "setInterval").mockImplementation(((callback: () => void, delay?: number) => {
      // Only the page's own five-second poll is tracked; other widgets keep their timers.
      if (delay !== 5000) return 0;
      timers.set(nextId, callback);
      return nextId++;
    }) as unknown as typeof window.setInterval);
    vi.spyOn(window, "clearInterval").mockImplementation(((id: number) => void timers.delete(id)) as typeof window.clearInterval);
    let pages = 0;
    get.mockImplementation(async (path: string) => {
      if (path.includes("/audience?")) return { count: 1, label: "" };
      pages += 1;
      return pages === 1 ? pageData({ history: [historyRow({ status: "running", status_label: "در حال ارسال", is_active: true })] }) : pageData();
    });
    mount();
    await screen.findByText("در حال ارسال");
    expect(timers.size).toBe(1);
    timers.forEach((callback) => callback());
    await screen.findByText("۱ ناموفق");
    await waitFor(() => expect(timers.size).toBe(0));
  });

  it("lets the owner, and only the owner, delete several finished sends at once", async () => {
    const user = userEvent.setup();
    const owner = { is_platform: true, page_path: "/broadcast", recipient_limit: null, history: [historyRow({ id: 5 }), historyRow({ id: 6 }), historyRow({ id: 7, status: "running", is_active: true, status_label: "در حال ارسال" })] };
    serve(pageData(owner));
    mount("owner");
    const boxes = await screen.findAllByRole("checkbox", { name: /انتخاب ردیف/ });
    await user.click(boxes[0]!);
    await user.click(await screen.findByRole("button", { name: /حذف.*۱/ }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    expect(action).toHaveBeenCalledWith("/broadcast/history/bulk-action", { action: "delete", ids: ["5"], return_to: "/broadcast" });
    cleanup();
    serve(pageData());
    mount();
    await screen.findByText("سلام به همه");
    expect(screen.queryAllByRole("checkbox", { name: /انتخاب ردیف/ })).toHaveLength(0);
  });
});
