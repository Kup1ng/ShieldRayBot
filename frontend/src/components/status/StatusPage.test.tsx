import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { NoticeCard, StatusPage } from "./StatusPage";
import type { Notice } from "./notice";

const HOSTILE = '"><script>alert(1)</script><img src=x onerror=alert(2)>';

function notice(patch: Partial<Notice> = {}): Notice {
  return {
    tone: "404",
    title: "صفحه پیدا نشد",
    message: "این آدرس وجود ندارد.",
    details: [],
    ref: "",
    guide: null,
    primary: { href: "/home", label: "بازگشت به داشبورد", fallback_href: "" },
    secondary: { href: "/login", label: "صفحه ورود", fallback_href: "" },
    form: null,
    footer: "",
    brand: "ShieldRay",
    version: "0.6.2",
    document_title: "",
    ...patch,
  };
}

function putMeta(value: unknown): void {
  const meta = document.createElement("meta");
  meta.setAttribute("name", "pg-notice");
  meta.setAttribute("content", JSON.stringify(value));
  document.head.appendChild(meta);
}

afterEach(() => {
  cleanup();
  document.head.innerHTML = "";
  document.title = "";
});

describe("status page", () => {
  it("shows the notice the server wrote into the head, with the brand, version and footer", async () => {
    putMeta({ ...notice(), footer: "اگر مشکل ادامه داشت، دوباره وارد شوید.", document_title: "صفحه پیدا نشد · ShieldRay" });
    render(<StatusPage />);
    expect(await screen.findByRole("heading", { name: "صفحه پیدا نشد" })).toBeTruthy();
    expect(screen.getByText("HTTP 404")).toBeTruthy();
    expect(screen.getByText("این آدرس وجود ندارد.")).toBeTruthy();
    expect(screen.getByText("v0.6.2")).toBeTruthy();
    expect(screen.getByText("اگر مشکل ادامه داشت، دوباره وارد شوید.")).toBeTruthy();
    await waitFor(() => expect(document.title).toBe("صفحه پیدا نشد · ShieldRay"));
  });

  it("falls back to a neutral card when the page carries no notice", async () => {
    render(<StatusPage />);
    expect(await screen.findByText("صفحه‌ای برای نمایش نیست")).toBeTruthy();
  });

  it("shows text as text: hostile values never become elements", async () => {
    putMeta(notice({ title: HOSTILE, message: HOSTILE, details: [HOSTILE], ref: HOSTILE, brand: HOSTILE, footer: HOSTILE }));
    const { container } = render(<StatusPage />);
    expect(await screen.findByRole("heading", { name: HOSTILE })).toBeTruthy();
    expect(container.querySelector("script, img[onerror]")).toBeNull();
  });
});

describe("notice card", () => {
  it("opens the buttons' addresses", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign });
    render(<NoticeCard notice={notice()} />);
    await userEvent.click(screen.getByRole("button", { name: "بازگشت به داشبورد" }));
    expect(assign).toHaveBeenCalledWith("/home");
    vi.unstubAllGlobals();
  });

  it("draws no buttons when the notice has none", () => {
    render(<NoticeCard notice={notice({ primary: null, secondary: null })} />);
    expect(screen.queryAllByRole("button")).toHaveLength(0);
  });

  it("renders the setup guide with code spans, the command and its copy button", () => {
    const guide = {
      heading: "چطور توکن بگیرم؟",
      steps: [
        { title: "۱. وصل شوید", body: "با SSH وارد شوید.", code: "" },
        { title: "۲. وضعیت", body: "اول `pgclock.sh` را بزنید:", code: 'cd "$(cat /usr/local/lib/pgclockbot/install_root)"\nbash pgclock.sh status' },
      ],
      note: "از `127.0.0.1` بدون لینک باز می‌شود.",
    };
    const { container } = render(<NoticeCard notice={notice({ tone: "403", guide, primary: null, secondary: null })} />);
    expect(screen.getByRole("heading", { name: "چطور توکن بگیرم؟" })).toBeTruthy();
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(container.querySelector("pre code")?.textContent).toContain("bash pgclock.sh status");
    const inline = Array.from(container.querySelectorAll("code")).map((code) => code.textContent);
    expect(inline).toEqual(expect.arrayContaining(["pgclock.sh", "127.0.0.1"]));
    expect(screen.getByRole("button", { name: "کپی دستور" })).toBeTruthy();
  });

  it("posts the test gateway's form to its own path with the hidden fields", () => {
    const form = { action: "/payments/settlement/mock/pay", fields: [{ name: "settlement_id", value: "7" }, { name: "token", value: HOSTILE }], submit_label: "پرداخت آزمایشی موفق" };
    const { container } = render(<NoticeCard notice={notice({ tone: "pending", form, primary: null, secondary: null })} />);
    const element = container.querySelector("form");
    expect(element?.getAttribute("method")).toBe("post");
    expect(element?.getAttribute("action")).toBe("/payments/settlement/mock/pay");
    expect(Array.from(container.querySelectorAll("input[type=hidden]")).map((input) => [input.getAttribute("name"), (input as HTMLInputElement).value])).toEqual([
      ["settlement_id", "7"],
      ["token", HOSTILE],
    ]);
    expect(screen.getByRole("button", { name: "پرداخت آزمایشی موفق" }).getAttribute("type")).toBe("submit");
  });

  it("shows the payer's result without panel buttons: title, message and the bot button", () => {
    render(
      <NoticeCard
        notice={notice({
          tone: "ok",
          title: "پرداخت تأیید شد",
          message: "می‌توانید به تلگرام برگردید.",
          primary: { href: "tg://resolve?domain=shop", label: "بازگشت به ربات", fallback_href: "https://t.me/shop" },
          secondary: null,
          version: "",
        })}
      />,
    );
    expect(screen.getByRole("heading", { name: "پرداخت تأیید شد" })).toBeTruthy();
    expect(screen.queryByText(/HTTP/)).toBeNull();
    expect(screen.getAllByRole("button").map((button) => button.textContent)).toEqual(["بازگشت به ربات"]);
  });
});
