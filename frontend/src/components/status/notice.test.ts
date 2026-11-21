import { afterEach, describe, expect, it, vi } from "vitest";

import { codeSegments, kickerOf, linkHref, openLink, parseNotice, readNotice, sitePath, TELEGRAM_FALLBACK_MS, toneStyle } from "./notice";

afterEach(() => {
  document.head.innerHTML = "";
  vi.useRealTimers();
});

function putMeta(content: string): void {
  const meta = document.createElement("meta");
  meta.setAttribute("name", "pg-notice");
  meta.setAttribute("content", content);
  document.head.appendChild(meta);
}

describe("parseNotice", () => {
  it("keeps the fields the server sent and fills the rest with empty values", () => {
    const notice = parseNotice({ tone: "404", title: "صفحه پیدا نشد", message: "m", primary: { href: "/home", label: "داشبورد" } });
    expect(notice).toMatchObject({ tone: "404", title: "صفحه پیدا نشد", message: "m", details: [], ref: "", guide: null, secondary: null, form: null });
    expect(notice?.primary).toEqual({ href: "/home", label: "داشبورد", fallback_href: "" });
  });

  it("refuses anything that is not a notice with a title", () => {
    for (const bad of [null, undefined, "x", 5, [], {}, { title: 5 }, { title: "" }]) expect(parseNotice(bad)).toBeNull();
  });

  it("drops a link that leaves the site or uses a script address", () => {
    const notice = parseNotice({
      title: "t",
      primary: { href: "javascript:alert(1)", label: "x" },
      secondary: { href: "//evil.example/", label: "y" },
    });
    expect(notice?.primary).toBeNull();
    expect(notice?.secondary).toBeNull();
  });

  it("keeps the Telegram link and its https fallback, and drops an unsafe fallback", () => {
    const ok = parseNotice({ title: "t", primary: { href: "tg://resolve?domain=bot", label: "ربات", fallback_href: "https://t.me/bot" } });
    expect(ok?.primary).toEqual({ href: "tg://resolve?domain=bot", label: "ربات", fallback_href: "https://t.me/bot" });
    const bad = parseNotice({ title: "t", primary: { href: "tg://resolve?domain=bot", label: "ربات", fallback_href: "javascript:1" } });
    expect(bad?.primary?.fallback_href).toBe("");
  });

  it("accepts a post form only to a path on this site", () => {
    const form = { action: "/payments/settlement/mock/pay", fields: [{ name: "token", value: "t" }, { name: "", value: "x" }], submit_label: "پرداخت" };
    expect(parseNotice({ title: "t", form })?.form).toEqual({ action: form.action, fields: [{ name: "token", value: "t" }], submit_label: "پرداخت" });
    expect(parseNotice({ title: "t", form: { ...form, action: "https://evil.example/pay" } })?.form).toBeNull();
  });

  it("bounds long text and the number of list items", () => {
    const notice = parseNotice({ title: "x".repeat(5000), details: Array.from({ length: 50 }, () => "d"), guide: { steps: Array.from({ length: 50 }, () => ({ title: "s" })) } });
    expect(notice?.title.length).toBe(2000);
    expect(notice?.details.length).toBe(12);
    expect(notice?.guide?.steps.length).toBe(12);
  });
});

describe("readNotice", () => {
  it("reads the notice from the meta tag", () => {
    putMeta(JSON.stringify({ tone: "ok", title: "پرداخت تأیید شد" }));
    expect(readNotice()?.title).toBe("پرداخت تأیید شد");
  });

  it("answers null for a missing or damaged tag", () => {
    expect(readNotice()).toBeNull();
    putMeta("{not json");
    expect(readNotice()).toBeNull();
  });
});

describe("links", () => {
  it("allows panel paths, the Telegram app link and https only", () => {
    expect(sitePath("/home?x=1")).toBe("/home?x=1");
    for (const bad of ["//evil.example", "/\\evil", "/a\nb", "home", ""]) expect(sitePath(bad)).toBe("");
    expect(linkHref("tg://resolve?domain=bot")).toBe("tg://resolve?domain=bot");
    expect(linkHref("https://t.me/bot")).toBe("https://t.me/bot");
    for (const bad of ["http://t.me/bot", "javascript:alert(1)", "data:text/html,x", "https://t.me/\nbot", ""]) expect(linkHref(bad)).toBe("");
  });
});

describe("codeSegments", () => {
  it("marks the text between backticks as code", () => {
    expect(codeSegments("اول `cd /root` بعد `ls`")).toEqual([
      { text: "اول ", code: false },
      { text: "cd /root", code: true },
      { text: " بعد ", code: false },
      { text: "ls", code: true },
    ]);
    expect(codeSegments("بدون کد")).toEqual([{ text: "بدون کد", code: false }]);
    expect(codeSegments("")).toEqual([]);
  });
});

describe("tone", () => {
  it("labels HTTP codes only and has a style for every tone", () => {
    expect(kickerOf("404")).toBe("HTTP 404");
    expect(kickerOf("ok")).toBe("");
    for (const tone of ["ok", "200", "warn", "pending", "error", "403", "404", "500", "405"]) expect(toneStyle(tone).icon).toMatch(/^solar:/);
    expect(toneStyle("ok").tile).toBe("green");
    expect(toneStyle("500").tile).toBe("red");
  });
});

describe("openLink", () => {
  function fakeWindow(telegram?: { openTelegramLink: (url: string) => void }, hidden = false) {
    const assign = vi.fn();
    const win = { Telegram: telegram ? { WebApp: telegram } : undefined, location: { assign }, document: { hidden }, setTimeout: window.setTimeout.bind(window) };
    return { win: win as unknown as Window, assign };
  }

  it("opens a site path in this window", () => {
    const { win, assign } = fakeWindow();
    openLink({ href: "/home", fallback_href: "" }, win);
    expect(assign).toHaveBeenCalledWith("/home");
  });

  it("hands the https address to Telegram when the page runs inside it", () => {
    const open = vi.fn();
    const { win, assign } = fakeWindow({ openTelegramLink: open });
    openLink({ href: "tg://resolve?domain=bot", fallback_href: "https://t.me/bot" }, win);
    expect(open).toHaveBeenCalledWith("https://t.me/bot");
    expect(assign).not.toHaveBeenCalled();
  });

  it("falls back to https when the tg link leaves the page visible", () => {
    vi.useFakeTimers();
    const { win, assign } = fakeWindow();
    openLink({ href: "tg://resolve?domain=bot", fallback_href: "https://t.me/bot" }, win);
    expect(assign).toHaveBeenCalledWith("tg://resolve?domain=bot");
    vi.advanceTimersByTime(TELEGRAM_FALLBACK_MS);
    expect(assign).toHaveBeenLastCalledWith("https://t.me/bot");
  });

  it("does not fall back once the Telegram app took over (the page is hidden)", () => {
    vi.useFakeTimers();
    const { win, assign } = fakeWindow(undefined, true);
    openLink({ href: "tg://resolve?domain=bot", fallback_href: "https://t.me/bot" }, win);
    vi.advanceTimersByTime(TELEGRAM_FALLBACK_MS);
    expect(assign).toHaveBeenCalledTimes(1);
  });
});
