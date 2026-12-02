import { describe, expect, it } from "vitest";

import { suggestionText } from "./CancellationsTab";

describe("cancellation suggestion line", () => {
  it("names the amount, what was paid and the share left", () => {
    expect(suggestionText({ suggested_refund: 60_000, paid_amount: 100_000, remaining_percent: 60 })).toBe(
      "پیشنهاد طبق قانون فروشگاه: ۶۰٬۰۰۰ تومان (از ۱۰۰٬۰۰۰ تومان، ۶۰٪ باقی‌مانده)",
    );
  });

  it("says nothing for a request made before the rule existed", () => {
    expect(suggestionText({ suggested_refund: null, paid_amount: null, remaining_percent: null })).toBeNull();
  });
});
