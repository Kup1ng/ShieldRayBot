import { describe, expect, it } from "vitest";

import { durationText, renewalRows } from "./renewalPreview";
import type { RenewPreview } from "./types";

const GB = 1024 ** 3;
const DAY = 86400;

const base = { plan_name: "۲۵ گیگ", request_key: "a".repeat(32), price: 100 } as unknown as RenewPreview;

describe("renewal preview figures", () => {
  it("writes time in whole days and hours with Persian digits", () => {
    expect(durationText(6.97 * DAY)).toBe("۶ روز و ۲۳ ساعت");
    expect(durationText(30 * DAY)).toBe("۳۰ روز");
    expect(durationText(5 * 3600)).toBe("۵ ساعت");
    expect(durationText(600)).toBe("کمتر از ۱ ساعت");
    expect(durationText(0)).toBe("۰ روز");
    expect(durationText(null)).toBe("نامحدود");
  });

  it("lists volume and time before and after, and the new expiry in the Persian calendar", () => {
    const rows = renewalRows({
      ...base,
      terms: { volume_bytes: 25 * GB, duration_seconds: 30 * DAY, carry_remaining: true },
      remaining_bytes: 11.8 * GB,
      result_remaining_bytes: 36.8 * GB,
      remaining_seconds: 6.97 * DAY,
      result_seconds: 36.97 * DAY,
      result_expire: Date.UTC(2026, 11, 31, 12) / 1000,
      pending_start: false,
      carry_remaining: true,
    });
    expect(rows?.map((r) => [r.label, r.value, r.note ?? ""])).toEqual([
      ["حجم مانده", "۱۱٫۸ گیگ", "منتقل می‌شود"],
      ["حجم پلن", "۲۵ گیگ", ""],
      ["حجم پس از تمدید", "۳۶٫۸ گیگ", ""],
      ["زمان مانده", "۶ روز و ۲۳ ساعت", "منتقل می‌شود"],
      ["زمان پلن", "۳۰ روز", ""],
      ["زمان پس از تمدید", "۳۶ روز و ۲۳ ساعت", ""],
      ["انقضای جدید", "۱۰ دی ۱۴۰۵", ""],
    ]);
    expect(rows?.map((r) => r.value).join(" ")).not.toMatch(/[0-9]/);
  });

  it("says unlimited, used up, not carried and waiting for the first connection", () => {
    const rows = renewalRows({
      ...base,
      terms: { volume_bytes: null, duration_seconds: 0, carry_remaining: false },
      remaining_bytes: 0,
      result_remaining_bytes: null,
      remaining_seconds: 5 * DAY,
      result_seconds: 35 * DAY,
      result_expire: null,
      pending_start: true,
      carry_remaining: false,
    });
    const byLabel = Object.fromEntries((rows ?? []).map((r) => [r.label, r]));
    expect(byLabel["حجم مانده"]).toEqual({ label: "حجم مانده", value: "۰ گیگ", note: "منتقل نمی‌شود" });
    expect(byLabel["حجم پلن"].value).toBe("نامحدود");
    expect(byLabel["زمان پلن"].value).toBe("نامحدود");
    expect(byLabel["زمان پس از تمدید"].note).toBe("پس از اتصال");
    expect(byLabel["انقضای جدید"]).toBeUndefined();
  });

  it("leaves an older reply with text lines only to those lines", () => {
    expect(renewalRows({ ...base, terms: {}, lines: ["حجم پس از تمدید: ۱۷ گیگ"] })).toBeNull();
  });
});
