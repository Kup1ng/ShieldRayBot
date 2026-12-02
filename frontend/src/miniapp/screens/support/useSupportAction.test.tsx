import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { customerMe, fakeApi, renderMini } from "../../test/harness";
import { installTelegram } from "../../test/telegram";
import type { MePayload } from "../../types";
import { AccountScreen } from "../account/AccountScreen";
import { HomeScreen } from "../home/HomeScreen";
import { RouteProbe, currentView } from "../shop/shopTestKit";

const LINK = "https://t.me/some_support";

function meWith(support: { support_mode?: "ticket" | "link"; support_url?: string }): MePayload {
  const base = customerMe();
  return customerMe({ customer: { ...base.customer, ...support } });
}

function mount(me: MePayload, screen: "home" | "account" = "home") {
  fakeApi({ "GET /api/mini/me": () => ({ json: me }) });
  return renderMini(
    <>
      {screen === "home" ? <HomeScreen /> : <AccountScreen />}
      <RouteProbe />
    </>,
    { me, route: { view: screen } },
  );
}

const supportButton = () => screen.getByRole("button", { name: /^پشتیبانی/ });

afterEach(() => {
  vi.restoreAllMocks();
});

describe("the support button", () => {
  it("opens the ticket screen when no mode is sent (older servers) or the mode is ticket", async () => {
    for (const me of [customerMe(), meWith({ support_mode: "ticket", support_url: "" })]) {
      const tg = installTelegram();
      const { unmount } = mount(me);
      await userEvent.setup().click(supportButton());
      expect(currentView()).toBe("support");
      expect(tg.tg.openTelegramLink).not.toHaveBeenCalled();
      unmount();
    }
  });

  it("opens a t.me link in Telegram and stays on the home screen in link mode", async () => {
    const tg = installTelegram();
    mount(meWith({ support_mode: "link", support_url: LINK }));
    await userEvent.setup().click(supportButton());
    expect(tg.tg.openTelegramLink.mock.calls).toEqual([[LINK]]);
    expect(tg.tg.openLink).not.toHaveBeenCalled();
    expect(currentView()).toBe("home");
  });

  it("opens any other https link through Telegram's link viewer", async () => {
    const tg = installTelegram();
    mount(meWith({ support_mode: "link", support_url: "https://wa.me/989121234567" }));
    await userEvent.setup().click(supportButton());
    expect(tg.tg.openLink.mock.calls).toEqual([["https://wa.me/989121234567"]]);
    expect(tg.tg.openTelegramLink).not.toHaveBeenCalled();
  });

  it("falls back to a new browser tab outside Telegram", async () => {
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    mount(meWith({ support_mode: "link", support_url: LINK }));
    await userEvent.setup().click(supportButton());
    expect(open).toHaveBeenCalledWith(LINK, "_blank", "noopener");
    expect(currentView()).toBe("home");
  });

  it("never opens an unsafe link: it shows the ticket screen instead", async () => {
    const tg = installTelegram();
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    mount(meWith({ support_mode: "link", support_url: "javascript:alert(1)" }));
    await userEvent.setup().click(supportButton());
    expect(tg.tg.openTelegramLink).not.toHaveBeenCalled();
    expect(tg.tg.openLink).not.toHaveBeenCalled();
    expect(open).not.toHaveBeenCalled();
    expect(currentView()).toBe("support");
  });

  it("keeps link mode without a link on the ticket screen", async () => {
    installTelegram();
    mount(meWith({ support_mode: "link", support_url: "" }));
    await userEvent.setup().click(supportButton());
    expect(currentView()).toBe("support");
  });

  it("behaves the same from the account shortcuts", async () => {
    const tg = installTelegram();
    mount(meWith({ support_mode: "link", support_url: LINK }), "account");
    await userEvent.setup().click(screen.getByRole("button", { name: "پشتیبانی" }));
    expect(tg.tg.openTelegramLink.mock.calls).toEqual([[LINK]]);
    expect(currentView()).toBe("account");
  });

  it("keeps the «پشتیبانی و تیکت‌ها» shortcut and the ticket screen in ticket mode", async () => {
    installTelegram();
    mount(meWith({ support_mode: "ticket" }), "account");
    await userEvent.setup().click(screen.getByRole("button", { name: "پشتیبانی و تیکت‌ها" }));
    expect(currentView()).toBe("support");
  });
});
