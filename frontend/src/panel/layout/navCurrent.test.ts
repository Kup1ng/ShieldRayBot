import { describe, expect, it } from "vitest";

import type { NavItem } from "../core/session";
import { isCurrentNavItem } from "./navCurrent";

function item(href: string, extra: Partial<NavItem> = {}): NavItem {
  return { id: href, href, label: href, icon: "", match: [], dot: null, tabs: [], ...extra };
}

const customer = item("/settings?tab=customer", { tabs: ["customer", "links", "limits", "naming"] });
const bot = item("/settings", { tabs: ["", "welcome", "messages"], match: ["/message-variables"] });

describe("isCurrentNavItem", () => {
  it("lights the customer area on its list and its pages only", () => {
    for (const tab of ["customer", "links", "naming"]) {
      expect(isCurrentNavItem(customer, "/settings", `?tab=${tab}`)).toBe(true);
      expect(isCurrentNavItem(bot, "/settings", `?tab=${tab}`)).toBe(false);
    }
  });

  it("lights the bot settings on its pages, the bare address and the message variables page", () => {
    expect(isCurrentNavItem(bot, "/settings", "")).toBe(true);
    expect(isCurrentNavItem(bot, "/settings", "?tab=messages")).toBe(true);
    expect(isCurrentNavItem(bot, "/message-variables", "")).toBe(true);
    expect(isCurrentNavItem(customer, "/settings", "")).toBe(false);
  });

  it("leaves a settings page that neither area holds to its own entry", () => {
    const panel = item("/settings?tab=general");
    expect(isCurrentNavItem(panel, "/settings", "?tab=general")).toBe(true);
    expect(isCurrentNavItem(bot, "/settings", "?tab=general")).toBe(false);
  });

  it("keeps prefix matching for items without tabs", () => {
    const finance = item("/finance", { match: ["/orders"] });
    expect(isCurrentNavItem(finance, "/orders/12", "")).toBe(true);
    expect(isCurrentNavItem(finance, "/ordersx", "")).toBe(false);
  });
});
