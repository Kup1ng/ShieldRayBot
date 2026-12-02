import { describe, expect, it } from "vitest";

import { confirmText, offerText } from "./CancellationSheet";
import type { CancellationOffer } from "./types";

const base: CancellationOffer = {
  can_request: true,
  blocked_reason: null,
  auto: false,
  refund: "remaining",
  fee_percent: 0,
  quote: { amount: 120_000, paid_amount: 200_000, remaining_percent: 60 },
};

describe("cancellation offer wording", () => {
  it("says an automatic refund lands at once and a manual one is only a suggestion", () => {
    expect(offerText({ ...base, auto: true })).toContain("همان لحظه لغو");
    expect(offerText(base)).toContain("مبلغ پیشنهادی");
    expect(offerText(base)).toContain("اپراتور");
  });

  it("names no amount when the panel gave no quote, and nothing back for a no-refund shop", () => {
    expect(offerText({ ...base, quote: null })).toBe("مبلغ برگشتی را اپراتور تعیین می‌کند و پس از تأیید به کیف پول برمی‌گردد.");
    expect(offerText({ ...base, refund: "none" })).toBe("با لغو این سرویس مبلغی برنمی‌گردد.");
  });

  it("warns that an automatic cancellation disables the service now", () => {
    expect(confirmText({ ...base, auto: true })).toContain("همین حالا لغو");
    expect(confirmText(null)).toContain("تا تأیید اپراتور فعال می‌ماند");
  });
});
