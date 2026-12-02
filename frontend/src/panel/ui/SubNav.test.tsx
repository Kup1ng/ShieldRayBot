import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SubNavLayout, subNavVisible, type SubNavItem } from "./SubNav";

const ITEMS: SubNavItem[] = [
  { key: "welcome", label: "خوش‌آمد", href: "/settings?tab=welcome" },
  { key: "profile", label: "پروفایل تلگرام", href: "/settings?tab=profile" },
  { key: "links", label: "لینک‌های سریع", href: "/settings?tab=links" },
];

afterEach(cleanup);

describe("sub navigation", () => {
  it("marks only the active page and keeps every page a real link", () => {
    render(
      <SubNavLayout label="صفحه‌های گروه" items={ITEMS} active="profile">
        <p>محتوا</p>
      </SubNavLayout>,
    );
    const nav = screen.getByRole("navigation", { name: "صفحه‌های گروه" });
    const current = screen.getAllByRole("link").filter((link) => link.getAttribute("aria-current") === "page");
    expect(current.map((link) => link.textContent)).toEqual(["پروفایل تلگرام"]);
    expect(nav.querySelectorAll("a")).toHaveLength(3);
    expect(screen.getByText("لینک‌های سریع").getAttribute("href")).toBe("/settings?tab=links");
    expect(screen.getByText("محتوا")).toBeTruthy();
  });

  it("calls onSelect for a plain click and leaves a modified click to the browser", async () => {
    const onSelect = vi.fn();
    render(
      <SubNavLayout label="صفحه‌ها" items={ITEMS} active="welcome" onSelect={onSelect}>
        <p>محتوا</p>
      </SubNavLayout>,
    );
    const user = userEvent.setup();
    await user.click(screen.getByText("لینک‌های سریع"));
    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onSelect).toHaveBeenCalledWith(ITEMS[2]);
    await user.keyboard("{Control>}");
    await user.click(screen.getByText("پروفایل تلگرام"));
    await user.keyboard("{/Control}");
    expect(onSelect).toHaveBeenCalledTimes(1);
  });

  it("is a vertical column from the lg width and a sideways strip below it", () => {
    render(
      <SubNavLayout label="صفحه‌ها" items={ITEMS} active="welcome">
        <p>محتوا</p>
      </SubNavLayout>,
    );
    const className = screen.getByRole("navigation", { name: "صفحه‌ها" }).className;
    expect(className).toContain("overflow-x-auto");
    expect(className).toContain("lg:flex-col");
    expect(className).toContain("lg:sticky");
    for (const link of screen.getAllByRole("link")) expect(link.className).toContain("whitespace-nowrap");
  });

  it("draws no menu for a single open page but keeps a single page that leads elsewhere", () => {
    expect(subNavVisible([ITEMS[0]!], "welcome")).toBe(false);
    expect(subNavVisible([ITEMS[0]!], "other")).toBe(true);
    expect(subNavVisible([], "welcome")).toBe(false);
    render(
      <SubNavLayout label="صفحه‌ها" items={[ITEMS[0]!]} active="welcome">
        <p>محتوا</p>
      </SubNavLayout>,
    );
    expect(screen.queryByRole("navigation")).toBeNull();
    expect(screen.getByText("محتوا")).toBeTruthy();
  });

  it("escapes a hostile label instead of inserting markup", () => {
    const hostile = [{ key: "x", label: "<img src=x onerror=alert(1)>", href: "/settings?tab=x" }, ITEMS[0]!];
    const { container } = render(
      <SubNavLayout label="صفحه‌ها" items={hostile} active="welcome">
        <p>محتوا</p>
      </SubNavLayout>,
    );
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeTruthy();
  });
});
