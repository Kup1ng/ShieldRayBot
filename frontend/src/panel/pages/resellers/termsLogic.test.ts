import { describe, expect, it } from "vitest";

import { isBelowCost, levelError, margin, monthLabel, parseSalePrice, percentError, planIdsFrom, remainingToNext, standingSentence, termsBody, termsError, wholeNumber } from "./termsLogic";
import type { Standing } from "./termsTypes";

const LEVEL_STANDING: Standing = { mode: "level", percent: 10, month_key: "1405-08", monthly_total: 800_000, level_id: 1, level_title: "نقره‌ای", next_level_min: 1_000_000, next_level_percent: 15 };

describe("typed numbers", () => {
  it("reads Persian digits and grouping, and refuses anything that is not a whole number", () => {
    expect(wholeNumber("۱۲٬۵۰۰")).toBe(12500);
    expect(wholeNumber("12,500")).toBe(12500);
    expect(wholeNumber("")).toBeNull();
    expect(wholeNumber("abc")).toBeNull();
  });

  it("accepts a percent only from 0 to 100", () => {
    expect(percentError("0")).toBeNull();
    expect(percentError("100")).toBeNull();
    expect(percentError("101")).not.toBeNull();
    expect(percentError("")).not.toBeNull();
  });
});

describe("a shop's terms", () => {
  it("needs a percent only in fixed mode, and a plan when the scope is a selection", () => {
    expect(termsError({ mode: "level", percent: "", scope: "all", selected: [] })).toBeNull();
    expect(termsError({ mode: "fixed", percent: "", scope: "all", selected: [] })).not.toBeNull();
    expect(termsError({ mode: "fixed", percent: "20", scope: "all", selected: [] })).toBeNull();
    expect(termsError({ mode: "level", percent: "", scope: "selected", selected: [] })).not.toBeNull();
    expect(termsError({ mode: "level", percent: "", scope: "selected", selected: [3] })).toBeNull();
  });

  it("sends no percent in level mode and no plan ids when every plan is sold", () => {
    expect(termsBody({ mode: "level", percent: "40", scope: "all", selected: [3] })).toEqual({ discount_mode: "level", discount_percent: 0, plan_scope: "all", selected_plan_ids: [] });
    expect(termsBody({ mode: "fixed", percent: "۲۰", scope: "selected", selected: [3, 5] })).toEqual({ discount_mode: "fixed", discount_percent: 20, plan_scope: "selected", selected_plan_ids: [3, 5] });
  });

  it("turns checkbox values into sorted, distinct ids", () => {
    expect(planIdsFrom(["5", "3", "5", "x", "0"])).toEqual([3, 5]);
  });
});

describe("standing", () => {
  it("says how much is left to the next level, and nothing for the top level or a fixed percent", () => {
    expect(remainingToNext(LEVEL_STANDING)).toBe(200_000);
    expect(remainingToNext({ ...LEVEL_STANDING, next_level_min: null, next_level_percent: null })).toBeNull();
    expect(remainingToNext({ ...LEVEL_STANDING, mode: "fixed" })).toBeNull();
  });

  it("describes each of the three states in a sentence", () => {
    expect(standingSentence(LEVEL_STANDING)).toContain("«نقره‌ای»");
    expect(standingSentence(LEVEL_STANDING)).toContain("۱۵٪");
    expect(standingSentence({ ...LEVEL_STANDING, next_level_min: null, next_level_percent: null })).toContain("بالاترین سطح");
    expect(standingSentence({ ...LEVEL_STANDING, mode: "fixed", percent: 20 })).toContain("ثابت");
    expect(standingSentence({ ...LEVEL_STANDING, level_id: null, level_title: null, percent: 0 })).toContain("هنوز به هیچ سطحی");
  });

  it("speaks about the shop in the third person on the Owner's page", () => {
    const none = { ...LEVEL_STANDING, level_id: null, level_title: null, percent: 0 };
    expect(standingSentence(none, "owner")).toContain("این نماینده هنوز به هیچ سطحی نرسیده است");
    expect(standingSentence(LEVEL_STANDING, "owner")).toMatch(/٪ می‌رسد.$/);
    expect(standingSentence(LEVEL_STANDING)).toMatch(/٪ می‌رسید.$/);
  });

  it("names the Jalali month from its key", () => {
    expect(monthLabel("1405-08")).toBe("آبان ۱۴۰۵");
    expect(monthLabel("garbage")).toBe("این ماه");
  });
});

describe("levels", () => {
  it("needs a title of 1 to 64 characters, a whole minimum and a percent up to 100", () => {
    expect(levelError({ title: "نقره‌ای", minimum: "1000000", percent: "10" })).toBeNull();
    expect(levelError({ title: "  ", minimum: "1", percent: "10" })).not.toBeNull();
    expect(levelError({ title: "x".repeat(65), minimum: "1", percent: "10" })).not.toBeNull();
    expect(levelError({ title: "a", minimum: "", percent: "10" })).not.toBeNull();
    expect(levelError({ title: "a", minimum: "1", percent: "150" })).not.toBeNull();
    expect(levelError({ title: "a", minimum: "0", percent: "0" })).toBeNull();
  });
});

describe("sale price", () => {
  it("must be a positive whole number within the server's limit", () => {
    expect(parseSalePrice("۱۵۰٬۰۰۰")).toEqual({ value: 150000, error: null });
    expect(parseSalePrice("0").value).toBeNull();
    expect(parseSalePrice("").error).not.toBeNull();
    expect(parseSalePrice("2000000001").value).toBeNull();
    expect(parseSalePrice("2000000000").value).toBe(2_000_000_000);
  });

  it("measures the margin against the cost and flags a price under it", () => {
    expect(margin(150_000, 120_000)).toBe(30_000);
    expect(margin(100_000, 120_000)).toBe(-20_000);
    expect(isBelowCost(100_000, 120_000)).toBe(true);
    expect(isBelowCost(120_000, 120_000)).toBe(false);
  });
});
