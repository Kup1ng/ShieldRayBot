import { describe, expect, it } from "vitest";

import { carryLossText, durationText, renewalRows } from "./renewalPreview";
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
    expect(byLabel["حجم مانده"]).toEqual({ label: "حجم مانده", value: "۰ گیگ", note: "از بین می‌رود" });
    expect(byLabel["حجم پلن"].value).toBe("نامحدود");
    expect(byLabel["زمان پلن"].value).toBe("نامحدود");
    expect(byLabel["زمان پس از تمدید"].note).toBe("پس از اتصال");
    expect(byLabel["انقضای جدید"]).toBeUndefined();
  });

  it("names what a plan that does not carry over loses, and what is left, in Persian figures", () => {
    const text = carryLossText({
      ...base,
      terms: { volume_bytes: 25 * GB, duration_seconds: 30 * DAY, carry_remaining: false },
      remaining_bytes: 7 * GB,
      result_remaining_bytes: 25 * GB,
      remaining_seconds: 5 * DAY,
      result_seconds: 30 * DAY,
      carry_remaining: false,
    });
    expect(text).toBe(
      "با این تمدید، ۷ گیگ حجم و ۵ روز زمان باقی‌ماندهٔ فعلی شما از بین می‌رود و به دورهٔ جدید منتقل نمی‌شود. " +
        "بعد از تمدید فقط ۲۵ گیگ حجم و ۳۰ روز زمانِ همین پلن را خواهید داشت.",
    );
  });

  it("names only the part a plan drops, and marks each row on its own", () => {
    const preview = {
      ...base,
      terms: { volume_bytes: 25 * GB, duration_seconds: 30 * DAY },
      remaining_bytes: 7 * GB,
      result_remaining_bytes: 25 * GB,
      remaining_seconds: 5 * DAY,
      result_seconds: 35 * DAY,
      carry_remaining: false,
      carry_volume: false,
      carry_time: true,
    };
    expect(carryLossText(preview)).toBe(
      "با این تمدید، ۷ گیگ حجم باقی‌ماندهٔ فعلی شما از بین می‌رود و به دورهٔ جدید منتقل نمی‌شود. " +
        "بعد از تمدید فقط ۲۵ گیگ حجم و ۳۵ روز زمانِ همین پلن را خواهید داشت.",
    );
    const notes = Object.fromEntries((renewalRows(preview) ?? []).map((r) => [r.label, r.note]));
    expect(notes["حجم مانده"]).toBe("از بین می‌رود");
    expect(notes["زمان مانده"]).toBe("منتقل می‌شود");
  });

  it("warns of no loss when the plan carries over or nothing is left", () => {
    const figures = { remaining_bytes: 7 * GB, remaining_seconds: 5 * DAY, result_remaining_bytes: 32 * GB, result_seconds: 35 * DAY };
    expect(carryLossText({ ...base, terms: {}, ...figures, carry_remaining: true })).toBeNull();
    expect(carryLossText({ ...base, terms: {}, ...figures, remaining_bytes: 0, remaining_seconds: 0, carry_remaining: false })).toBeNull();
    expect(carryLossText({ ...base, terms: {}, lines: ["x"], carry_remaining: false })).toBeNull();
  });

  it("leaves an older reply with text lines only to those lines", () => {
    expect(renewalRows({ ...base, terms: {}, lines: ["حجم پس از تمدید: ۱۷ گیگ"] })).toBeNull();
  });
});
