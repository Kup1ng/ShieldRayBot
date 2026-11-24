import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PanelTabs } from "./PanelTabs";

afterEach(cleanup);

describe("web panel tabs", () => {
  it("holds «امنیت» inside the same tab list as the other five and selects it on its page", () => {
    render(<PanelTabs active="security" />);
    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((tab) => tab.textContent)).toEqual(["عمومی", "بکاپ", "ظاهر و برند", "دامنه‌ها", "آپدیت", "امنیت"]);
    expect(screen.getByRole("tab", { name: "امنیت" }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByRole("tab", { name: "عمومی" }).getAttribute("aria-selected")).toBe("false");
    expect(screen.queryByRole("link", { name: "امنیت" })).toBeNull();
  });

  it("switches a settings tab in place and sends «امنیت» to its own page", async () => {
    const assign = vi.fn();
    Object.defineProperty(window, "location", { configurable: true, value: { ...window.location, assign } });
    const onTab = vi.fn();
    render(<PanelTabs active="general" onTab={onTab} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("tab", { name: "بکاپ" }));
    expect(onTab).toHaveBeenCalledWith("backup");
    expect(assign).not.toHaveBeenCalled();
    await user.click(screen.getByRole("tab", { name: "امنیت" }));
    expect(assign).toHaveBeenCalledWith("/security");
    expect(onTab).toHaveBeenCalledTimes(1);
  });

  it("goes to the settings page from the security page", async () => {
    const assign = vi.fn();
    Object.defineProperty(window, "location", { configurable: true, value: { ...window.location, assign } });
    render(<PanelTabs active="security" />);
    await userEvent.setup().click(screen.getByRole("tab", { name: "آپدیت" }));
    expect(assign).toHaveBeenCalledWith("/settings?tab=update");
  });
});
