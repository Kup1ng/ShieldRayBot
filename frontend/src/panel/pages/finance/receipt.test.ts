import { describe, expect, it } from "vitest";

import { receiptMenuLabel, receiptPhotoUrl, stepReceipt } from "./receipt";

describe("receipt photos", () => {
  it("keeps the plain address for one photo and numbers several", () => {
    expect(receiptPhotoUrl(7, 0, 1)).toBe("/payments/7/receipt");
    expect(receiptPhotoUrl(7, 2, 3)).toBe("/payments/7/receipt?n=2");
  });

  it("stops stepping at the first and the last photo", () => {
    expect(stepReceipt(0, -1, 3)).toBe(0);
    expect(stepReceipt(1, 1, 3)).toBe(2);
    expect(stepReceipt(2, 1, 3)).toBe(2);
  });

  it("shows the count in the menu label only for several photos", () => {
    expect(receiptMenuLabel(1)).toBe("مشاهده رسید");
    expect(receiptMenuLabel(3)).toBe("مشاهده رسید (۳)");
  });
});
