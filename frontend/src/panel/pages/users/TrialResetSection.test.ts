import { describe, expect, it } from "vitest";

import { groupLine } from "./TrialResetSection";

describe("trial reset group line", () => {
  it("counts who is ready and who took the trial", () => {
    expect(groupLine({ ready: 3, trials: 8 })).toBe("۳ نفر آمادهٔ تست دوباره · از ۸ تست‌گرفته");
    expect(groupLine({ ready: 0, trials: 2 })).toBe("کسی برای ریست نیست · از ۲ تست‌گرفته");
  });
});
