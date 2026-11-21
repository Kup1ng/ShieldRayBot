import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelGet: (path: string) => get(path) };
});
vi.mock("../../layout/PanelShell", () => ({ PanelShell: ({ children }: { children: React.ReactNode }) => <>{children}</> }));

import { HUB_PATH, MarketingHub, MarketingHubPage, sitePath } from "./MarketingHubPage";
import type { MarketingHub as HubData } from "./types";

const HUB: HubData = {
  groups: [
    {
      key: "club",
      label: "باشگاه مشتریان",
      rows: [
        { label: "باشگاه", href: "/loyalty?tab=overview", description: "امتیاز، سطح‌ها، جوایز", icon: "solar:cup-star-bold" },
        { label: "تراکنش‌ها", href: "/loyalty?tab=transactions", description: "تعدیل دستی امتیاز", icon: "solar:bill-list-bold" },
      ],
    },
    {
      key: "messages",
      label: "پیام و کمپین",
      rows: [{ label: "کمپین هدفمند", href: "/campaigns", description: "پیام به گروهی از کاربران", icon: "solar:target-bold" }],
    },
  ],
};

beforeEach(() => {
  get.mockReset();
});
afterEach(() => {
  cleanup();
  window.history.replaceState(null, "", "/");
});

describe("marketing list page", () => {
  it("reads the list from its endpoint and shows each group with a link per section", async () => {
    get.mockResolvedValue(HUB);
    render(<MarketingHubPage />);
    expect(await screen.findByRole("heading", { name: "باشگاه مشتریان" })).toBeTruthy();
    expect(get).toHaveBeenCalledWith(HUB_PATH);
    const links = screen.getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual(["/loyalty?tab=overview", "/loyalty?tab=transactions", "/campaigns"]);
    const first = links[0]!;
    expect(within(first).getByText("باشگاه")).toBeTruthy();
    expect(within(first).getByText("امتیاز، سطح‌ها، جوایز")).toBeTruthy();
  });

  it("shows a loading state while the list is read", () => {
    get.mockReturnValue(new Promise(() => undefined));
    const { container } = render(<MarketingHubPage />);
    expect(container.querySelector('[aria-busy="true"]')).toBeTruthy();
  });

  it("shows the server's message with a retry when the list is refused", async () => {
    get.mockRejectedValue(new Error("دسترسی به بازاریابی ندارید"));
    render(<MarketingHubPage />);
    expect(await screen.findByText("دسترسی به بازاریابی ندارید")).toBeTruthy();
    expect(screen.getByRole("button", { name: /تلاش دوباره/ })).toBeTruthy();
  });

  it("shows an empty state instead of a blank page when no group has a usable row", () => {
    render(<MarketingHub hub={{ groups: [] }} />);
    expect(screen.getByText("بخشی برای نمایش نیست")).toBeTruthy();
  });

  it("escapes hostile text and never links a row that leaves the site", async () => {
    get.mockResolvedValue({
      groups: [
        {
          key: "club",
          label: "<img src=x onerror=alert(1)>",
          rows: [
            { label: "<b>x</b>", href: "/loyalty", description: "<script>alert(1)</script>", icon: "solar:cup-star-bold" },
            { label: "بیرونی", href: "//evil.example/", description: "", icon: "solar:cup-star-bold" },
            { label: "اسکریپت", href: "javascript:alert(1)", description: "", icon: "solar:cup-star-bold" },
          ],
        },
      ],
    });
    const { container } = render(<MarketingHubPage />);
    await waitFor(() => expect(screen.getByText("<b>x</b>")).toBeTruthy());
    expect(container.querySelector("img[onerror], script, b")).toBeNull();
    expect(screen.getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual(["/loyalty"]);
  });
});

describe("sitePath", () => {
  it("accepts panel paths only", () => {
    expect(sitePath("/loyalty?tab=overview")).toBe("/loyalty?tab=overview");
    for (const bad of ["//evil.example", "https://evil.example", "javascript:alert(1)", "/\\evil.example", "/a\tb", ""]) expect(sitePath(bad)).toBe("");
  });
});
