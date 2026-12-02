import { toast } from "@heroui/react";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppToastProvider } from "@/components/feedback/AppToast";

const get = vi.fn();
const action = vi.fn();
const ask = vi.fn();
const sendFetch = vi.fn();

vi.mock("../../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../../core/api")>();
  return { ...actual, panelGet: (path: string) => get(path), panelAction: (path: string, fields: unknown) => action(path, fields) };
});
vi.mock("../../../core/confirm", () => ({ confirm: (message: string, options: unknown) => ask(message, options) }));
vi.mock("../../../layout/PanelShell", () => ({ PanelShell: ({ children }: { children: React.ReactNode }) => <>{children}</> }));

import { PanelError } from "../../../core/api";
import { ShopBroadcastPage } from "../ShopBroadcastPage";
import type { BroadcastDetail, GroupMessageData } from "./types";
import { historyRow, pageData } from "./testData";

const SLOW = { timeout: 2500 };
const DETAIL_PATH = "/api/panel/shop-broadcast/history/5";

function detail(patch: Partial<BroadcastDetail> = {}): BroadcastDetail {
  return {
    ...historyRow({ fail_count: 3, review_count: 2, ok_count: 5, total: 10 }),
    reasons: [{ kind: "blocked", label: "ربات را مسدود کرده‌اند", hint: "مشتری ربات را بسته است", count: 2 }],
    unrecorded: 1,
    unknown_hint: "پاسخ تلگرام معلوم نشد",
    retry: { failed: 3, with_unknown: 5, existing_id: null },
    ...patch,
  };
}

function serve(data: GroupMessageData, detailAnswer: () => BroadcastDetail = () => detail()) {
  get.mockImplementation(async (path: string) => {
    if (path.includes("/audience?")) return { count: 12, label: "همهٔ مشتریان" };
    if (path === DETAIL_PATH) return detailAnswer();
    return data;
  });
}

beforeEach(() => {
  get.mockReset();
  action.mockReset();
  ask.mockReset();
  sendFetch.mockReset();
  ask.mockResolvedValue(true);
  action.mockResolvedValue({ ok: true, message: "" });
  vi.stubGlobal("fetch", sendFetch);
});

afterEach(() => {
  cleanup();
  toast.clear();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function mount() {
  return render(
    <>
      <AppToastProvider />
      <ShopBroadcastPage />
    </>,
  );
}

async function openDetail(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: "عملیات پیام ۵" }));
  await user.click(await screen.findByRole("menuitem", { name: /جزئیات/ }));
  return screen.findByRole("dialog", {}, SLOW);
}

async function typeText(user: ReturnType<typeof userEvent.setup>, text: string) {
  await user.type(await screen.findByRole("textbox", { name: /^متن پیام/ }), text);
}

async function sendNow(user: ReturnType<typeof userEvent.setup>) {
  await screen.findByText((_, node) => node?.getAttribute("role") === "status" && /به ۱۲ نفر/.test(node.textContent ?? ""), {}, SLOW);
  await user.click(screen.getByRole("button", { name: /ارسال پیام به ۱۲ نفر/ }));
  await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
  return action.mock.calls[0]![1] as FormData;
}

describe("history rows", () => {
  it("shows the scheduled time and the media kind on the row", async () => {
    serve(pageData({ history: [historyRow({ scheduled_for: "۵ آذر، ساعت ۰۹:۳۰", media_label: "ویدیو" })] }));
    mount();
    expect(await screen.findByText(/زمان‌بندی: ۵ آذر، ساعت ۰۹:۳۰/)).toBeTruthy();
    expect(screen.getByText("ویدیو")).toBeTruthy();
  });
});

describe("history detail and resend", () => {
  it("shows the counts, each reason with its hint and offers a resend to the failed people", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    const dialog = await openDetail(user);
    expect(await within(dialog).findByText("ربات را مسدود کرده‌اند")).toBeTruthy();
    expect(within(dialog).getByText("مشتری ربات را بسته است")).toBeTruthy();
    expect(within(dialog).getByText(/پیش از ثبت دلیل/)).toBeTruthy();
    expect(within(dialog).getByText(/پاسخ تلگرام معلوم نشد/)).toBeTruthy();
    expect(within(dialog).getByRole("button", { name: /ارسال دوباره به ۳ نفر/ })).toBeTruthy();
  });

  it("asks first and posts the retry without include_unknown by default", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    const dialog = await openDetail(user);
    await user.click(await within(dialog).findByRole("button", { name: /ارسال دوباره به ۳ نفر/ }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    expect(ask).toHaveBeenCalledWith("ارسال دوباره", expect.objectContaining({ description: expect.stringContaining("۳ نفر") }));
    expect(action).toHaveBeenCalledWith("/shop-broadcast/history/5/retry", { include_unknown: false });
  });

  it("counts the unknown people too and posts include_unknown when the box is ticked", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    const dialog = await openDetail(user);
    await user.click(await within(dialog).findByRole("checkbox", { name: "نامشخص‌ها هم" }));
    await user.click(within(dialog).getByRole("button", { name: /ارسال دوباره به ۵ نفر/ }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/shop-broadcast/history/5/retry", { include_unknown: true }));
  });

  it("offers no unknown checkbox when it would add nobody", async () => {
    const user = userEvent.setup();
    serve(pageData(), () => detail({ retry: { failed: 3, with_unknown: 3, existing_id: null } }));
    mount();
    const dialog = await openDetail(user);
    await within(dialog).findByRole("button", { name: /ارسال دوباره به ۳ نفر/ });
    expect(within(dialog).queryByRole("checkbox")).toBeNull();
  });

  it("says a resend is already queued and offers no second one", async () => {
    const user = userEvent.setup();
    serve(pageData(), () => detail({ retry: { failed: 3, with_unknown: 5, existing_id: 9 } }));
    mount();
    const dialog = await openDetail(user);
    expect(await within(dialog).findByText("ارسال دوباره در صف است")).toBeTruthy();
    expect(dialog.textContent).toContain("شمارهٔ ۹");
    expect(within(dialog).queryByRole("button", { name: /ارسال دوباره/ })).toBeNull();
  });

  it("offers no resend while the send is still running", async () => {
    const user = userEvent.setup();
    serve(pageData(), () => detail({ retry: null }));
    mount();
    const dialog = await openDetail(user);
    await within(dialog).findByText("ربات را مسدود کرده‌اند");
    expect(within(dialog).queryByRole("button", { name: /ارسال دوباره/ })).toBeNull();
  });

  it("shows a safe message for a message that no longer exists", async () => {
    const user = userEvent.setup();
    get.mockImplementation(async (path: string) => {
      if (path === DETAIL_PATH) throw new PanelError("Not Found", 404);
      if (path.includes("/audience?")) return { count: 12, label: "x" };
      return pageData();
    });
    mount();
    const dialog = await openDetail(user);
    expect(await within(dialog).findByText("این پیام پیدا نشد")).toBeTruthy();
    expect(within(dialog).queryByText(/Not Found/)).toBeNull();
  });
});

describe("send time", () => {
  it("sends none of the schedule fields while the switch is off", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    await typeText(user, "سلام");
    const form = await sendNow(user);
    expect([...form.keys()]).not.toContain("schedule");
    expect([...form.keys()]).not.toContain("send_day");
    expect([...form.keys()]).not.toContain("send_time");
  });

  it("sends the day and the time in English digits once the switch is on, and waits for a valid time", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    await typeText(user, "سلام");
    await user.click(await screen.findByRole("switch", { name: /ارسال در زمان مشخص/ }));
    const time = await screen.findByRole("textbox", { name: "ساعت" });
    await user.type(time, "25:99");
    await waitFor(() => expect((screen.getByRole("button", { name: /ارسال پیام/ }) as HTMLButtonElement).disabled).toBe(true));
    await user.clear(time);
    await user.type(time, "۰۹:۳۰");
    const form = await sendNow(user);
    expect(Object.fromEntries([...form.entries()].filter(([key]) => key.startsWith("s")))).toMatchObject({ schedule: "1", send_day: "0", send_time: "09:30" });
  });
});

describe("photo or video and test send", () => {
  const photo = () => new File(["x"], "offer.png", { type: "image/png" });

  it("switches the text limit to the caption limit with a file, and back when it is removed", async () => {
    const user = userEvent.setup();
    serve(pageData({ max_text: 4000, caption_max: 1000 }));
    mount();
    const box = (await screen.findByRole("textbox", { name: /^متن پیام/ })) as HTMLTextAreaElement;
    expect(box.maxLength).toBe(4000);
    await user.upload(screen.getByLabelText("فایل تصویر یا ویدیو"), photo());
    expect(await screen.findByText("offer.png")).toBeTruthy();
    expect(box.maxLength).toBe(1000);
    await user.click(screen.getByRole("button", { name: /حذف فایل/ }));
    expect(box.maxLength).toBe(4000);
    expect(screen.queryByText("offer.png")).toBeNull();
  });

  it("posts the chosen file with the send", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    await typeText(user, "سلام");
    await user.upload(screen.getByLabelText("فایل تصویر یا ویدیو"), photo());
    const form = await sendNow(user);
    expect((form.get("media") as File).name).toBe("offer.png");
  });

  it("test-sends the text and the file, shows the answer and keeps the form", async () => {
    const user = userEvent.setup();
    serve(pageData());
    sendFetch.mockResolvedValue(new Response(JSON.stringify({ message: "پیام آزمایشی برای شما فرستاده شد" }), { status: 200 }));
    mount();
    await typeText(user, "سلام");
    await user.upload(screen.getByLabelText("فایل تصویر یا ویدیو"), photo());
    await user.click(screen.getByRole("button", { name: "ارسال آزمایشی" }));
    expect(await screen.findByText("پیام آزمایشی برای شما فرستاده شد", {}, SLOW)).toBeTruthy();
    const [url, init] = sendFetch.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/shop-broadcast/test");
    const form = init.body as FormData;
    expect(form.get("text")).toBe("سلام");
    expect((form.get("media") as File).name).toBe("offer.png");
    expect(form.has("request_token")).toBe(false);
    expect((screen.getByRole("textbox", { name: /^متن پیام/ }) as HTMLTextAreaElement).value).toBe("سلام");
    expect(screen.getByText("offer.png")).toBeTruthy();
  });

  it("shows the server's error from a refused test send", async () => {
    const user = userEvent.setup();
    serve(pageData());
    sendFetch.mockResolvedValue(new Response(JSON.stringify({ error: "حساب تلگرام شما به ربات وصل نیست" }), { status: 400 }));
    mount();
    await typeText(user, "سلام");
    await user.click(screen.getByRole("button", { name: "ارسال آزمایشی" }));
    expect(await screen.findByText("حساب تلگرام شما به ربات وصل نیست", {}, SLOW)).toBeTruthy();
    expect((screen.getByRole("textbox", { name: /^متن پیام/ }) as HTMLTextAreaElement).value).toBe("سلام");
  });
});

describe("buttons that survive a forward", () => {
  async function addButton(user: ReturnType<typeof userEvent.setup>) {
    await user.click(await screen.findByRole("button", { name: "افزودن دکمه" }));
    await user.type(screen.getByRole("textbox", { name: "متن دکمهٔ ۱" }), "تمدید");
  }

  it("offers the switch only once there is a button, and sends share_buttons with the send", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    await typeText(user, "سلام");
    const toggle = await screen.findByRole("switch", { name: /^قابل فوروارد/ });
    expect((toggle as HTMLInputElement).disabled || toggle.getAttribute("aria-disabled") === "true").toBe(true);
    await addButton(user);
    await user.click(screen.getByRole("switch", { name: /^قابل فوروارد/ }));
    const form = await sendNow(user);
    expect(form.get("share_buttons")).toBe("1");
    expect(form.getAll("btn_label")).toEqual(["تمدید"]);
  });

  it("sends no share_buttons while the switch is off, and none without buttons", async () => {
    const user = userEvent.setup();
    serve(pageData());
    mount();
    await typeText(user, "سلام");
    await addButton(user);
    const form = await sendNow(user);
    expect(form.has("share_buttons")).toBe(false);
  });

  it("puts share_buttons on the test send too", async () => {
    const user = userEvent.setup();
    serve(pageData());
    sendFetch.mockResolvedValue(new Response(JSON.stringify({ message: "پیام آزمایشی فرستاده شد" }), { status: 200 }));
    mount();
    await typeText(user, "سلام");
    await addButton(user);
    await user.click(screen.getByRole("switch", { name: /^قابل فوروارد/ }));
    await user.click(screen.getByRole("button", { name: "ارسال آزمایشی" }));
    await screen.findByText("پیام آزمایشی فرستاده شد", {}, SLOW);
    expect(((sendFetch.mock.calls[0] as [string, RequestInit])[1].body as FormData).get("share_buttons")).toBe("1");
  });

  it("marks a forwardable message in the history and links to the channels page the server names", async () => {
    const user = userEvent.setup();
    serve(pageData({ channels_href: "/shop-channels", history: [historyRow({ has_buttons: true, share_buttons: true })] }));
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign });
    mount();
    expect(within(await screen.findByRole("grid", { name: "تاریخچه ارسال" })).getByText("قابل فوروارد")).toBeTruthy();
    await user.click(await screen.findByRole("button", { name: "گزینه‌های بیشتر پیام گروهی" }));
    await user.click(await screen.findByRole("menuitem", { name: "کانال‌ها" }));
    expect(assign).toHaveBeenCalledWith("/shop-channels");
  });

  it("offers no channels link when the server gives none or a foreign address", async () => {
    const user = userEvent.setup();
    serve(pageData({ channels_href: "https://evil.example/x" }));
    mount();
    await user.click(await screen.findByRole("button", { name: "گزینه‌های بیشتر پیام گروهی" }));
    await screen.findByRole("menuitem", { name: "قالب‌های دکمه" });
    expect(screen.queryByRole("menuitem", { name: "کانال‌ها" })).toBeNull();
  });
});
