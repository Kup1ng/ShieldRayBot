import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelGet: (path: string) => get(path) };
});
vi.mock("../../layout/PanelShell", () => ({ PanelShell: ({ children }: { children: React.ReactNode }) => <>{children}</> }));

import { CampaignsPage } from "./CampaignsPage";
import type { CampaignsData } from "./types";

const assign = vi.fn();

function campaigns(patch: Partial<CampaignsData> = {}): CampaignsData {
  return { group_href: "/shop-broadcast", sections: [], audiences: [{ value: "all", label: "همه" }], audience: "all", days: 7, count: 3, limit: 5000, campaigns: [], ...patch };
}

beforeEach(() => {
  get.mockReset();
  assign.mockReset();
  vi.stubGlobal("location", { ...window.location, pathname: "/campaigns", search: "", hash: "", assign });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("campaigns page", () => {
  it("links back to the group-message page it was merged into and draws no marketing tab strip", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(campaigns());
    const { container } = render(<CampaignsPage />);
    await user.click(await screen.findByRole("button", { name: "پیام گروهی" }));
    expect(assign).toHaveBeenCalledWith("/shop-broadcast");
    expect(container.querySelector("nav")).toBeNull();
  });

  it("goes to the owner's page for the owner", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(campaigns({ group_href: "/broadcast" }));
    render(<CampaignsPage />);
    await user.click(await screen.findByRole("button", { name: "پیام گروهی" }));
    expect(assign).toHaveBeenCalledWith("/broadcast");
  });

  it("does not follow an address that leaves the site", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(campaigns({ group_href: "//evil.example" }));
    render(<CampaignsPage />);
    await user.click(await screen.findByRole("button", { name: "پیام گروهی" }));
    expect(assign).not.toHaveBeenCalled();
  });

  it("shows the marketing tab strip and no group-message link for staff who may not open group messages", async () => {
    get.mockResolvedValue(
      campaigns({ group_href: "", sections: [{ key: "campaigns", label: "کمپین‌ها", href: "/campaigns" }, { key: "funnel", label: "قیف", href: "/funnel" }] }),
    );
    render(<CampaignsPage />);
    expect(await screen.findByText("انتخاب مخاطبان")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "پیام گروهی" })).toBeNull();
    expect(screen.getByText("قیف")).toBeTruthy();
  });

  it("keeps showing the audience and the count", async () => {
    get.mockResolvedValue(campaigns());
    render(<CampaignsPage />);
    expect(await screen.findByText("انتخاب مخاطبان")).toBeTruthy();
  });
});
