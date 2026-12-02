import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const action = vi.fn();

vi.mock("@/panel/core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/panel/core/api")>();
  return { ...actual, panelAction: (path: string, fields: unknown) => action(path, fields) };
});

import { LoginForm } from "./LoginForm";

beforeEach(() => {
  action.mockReset();
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

async function signIn(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("نام کاربری"), "owner");
  await user.type(screen.getByLabelText("رمز ورود"), "secret");
  await user.click(screen.getByRole("button", { name: /ورود/ }));
}

describe("login form errors", () => {
  it("shows the message the server answered with for a refused sign-in", async () => {
    action.mockResolvedValue({ ok: false, message: "نام کاربری یا رمز عبور اشتباه است." });
    render(<LoginForm />);
    await signIn(userEvent.setup());
    expect((await screen.findByRole("alert")).textContent).toContain("نام کاربری یا رمز عبور اشتباه است.");
    expect(action).toHaveBeenCalledWith("/login", { username: "owner", password: "secret" });
  });

  it("shows the lockout answer as it is", async () => {
    action.mockResolvedValue({ ok: false, message: "تعداد تلاش‌های ناموفق زیاد است. ۱۵ دقیقه دیگر دوباره تلاش کنید." });
    render(<LoginForm />);
    await signIn(userEvent.setup());
    expect((await screen.findByRole("alert")).textContent).toContain("۱۵ دقیقه");
  });

  it("shows the error a plain browser post left in the address and a success note", async () => {
    window.history.replaceState(null, "", "/login?err=%D9%86%D8%A7%D9%85%20%DA%A9%D8%A7%D8%B1%D8%A8%D8%B1%DB%8C%20%D8%A7%D8%B4%D8%AA%D8%A8%D8%A7%D9%87&ok=%D8%B1%D9%85%D8%B2%20%D8%AA%D8%BA%DB%8C%DB%8C%D8%B1%20%DA%A9%D8%B1%D8%AF");
    render(<LoginForm />);
    expect((await screen.findByRole("alert")).textContent).toContain("نام کاربری اشتباه");
    expect(screen.getByText("رمز تغییر کرد")).toBeTruthy();
  });

  it("never shows an English internal message from the address", async () => {
    window.history.replaceState(null, "", "/login?err=Traceback%20(most%20recent%20call)");
    render(<LoginForm />);
    await screen.findByRole("button", { name: /ورود/ });
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("login form restart hint", () => {
  it("says the service is restarting and hides the hint once the health check answers again", async () => {
    vi.useFakeTimers();
    window.history.replaceState(null, "", "/login?restarting=1");
    const answers = [false, false, true];
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: answers.shift() ?? true })));
    render(<LoginForm />);
    expect(screen.getByText("در حال ری‌استارت سرویس…")).toBeTruthy();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(800 * 4);
    });
    expect(screen.queryByText("در حال ری‌استارت سرویس…")).toBeNull();
    expect(window.location.search).toBe("");
  });

  it("shows the manual command when the service does not come back", async () => {
    vi.useFakeTimers();
    window.history.replaceState(null, "", "/login?restarting=1");
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: false })));
    render(<LoginForm />);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(800 * 46);
    });
    expect(screen.getByText(/sudo systemctl restart pgclockbot/)).toBeTruthy();
  });

  it("shows no hint without the flag", () => {
    render(<LoginForm />);
    expect(screen.queryByText("در حال ری‌استارت سرویس…")).toBeNull();
  });
});
