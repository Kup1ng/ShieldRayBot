import { describe, expect, it } from "vitest";

import { fa } from "../../core/format";
import { hiddenCopy, inboxAlerts } from "./inboxAlerts";
import type { InboxData } from "./types";

function inbox(overrides: Partial<InboxData> = {}): InboxData {
  return {
    has_items: true,
    hidden_count: 0,
    update: null,
    ticket_alert: null,
    shop_maintenance: false,
    customer_alerts_off: null,
    action_center: { has_items: false, entries: [], pending: 0, tickets: 0 },
    ...overrides,
  };
}

describe("inboxAlerts", () => {
  it("has no rows for an empty inbox", () => {
    expect(inboxAlerts(inbox())).toEqual([]);
  });

  it("builds each alert with the key the dismiss form expects", () => {
    const rows = inboxAlerts(
      inbox({
        update: { version: "1.0", remote_version: "1.1" },
        ticket_alert: { title: "تیکت", detail: "d", href: "/tickets", entity_id: "7" },
        shop_maintenance: true,
      }),
    );
    expect(rows.map((r) => r.key)).toEqual(["update", "ticket_alert", "shop_maintenance"]);
    expect(rows[0]).toMatchObject({ title: "نسخه 1.1 منتشر شده", detail: "نسخه فعلی شما 1.0 است." });
    expect(rows[1].entity).toBe("7");
    expect(rows.every((r) => r.entity === "" || r.key === "ticket_alert")).toBe(true);
    expect(rows[2].action).toEqual({ label: "تنظیمات", href: "/finance?tab=orders&settings=payment" });
  });

  it("asks to switch customer alerts on, linking only to a panel page", () => {
    const [row] = inboxAlerts(inbox({ customer_alerts_off: "/shop-settings?tab=notifications" }));
    expect(row.key).toBe("customer_alerts_off");
    expect(row.action.href).toBe("/shop-settings?tab=notifications");
    expect(inboxAlerts(inbox({ customer_alerts_off: "https://example.com" }))).toEqual([]);
  });

  it("explains the hidden-alerts card by what the inbox holds", () => {
    expect(hiddenCopy({ hidden_count: 2, has_items: false }).title).toBe(`${fa(2)} اعلان مخفی شده`);
    expect(hiddenCopy({ hidden_count: 0, has_items: false }).title).toBe("اعلانی برای نمایش نیست");
    expect(hiddenCopy({ hidden_count: 0, has_items: true }).title).toBe("مدیریت اعلان‌های مخفی");
  });
});
