import { describe, expect, it } from "vitest";

import { digitsOnly, faId, normalizeNumberText, toLatinDigits, toPersianDigits } from "./digits";

describe("digit scripts", () => {
  it("turns Persian and Arabic-Indic digits into English ones and leaves other text alone", () => {
    expect(toLatinDigits("۱۲۳٤٥٦ ali۱۲")).toBe("123456 ali12");
    expect(toLatinDigits(null)).toBe("");
  });

  it("shows English digits as Persian ones, with «٫» only between two digits", () => {
    expect(toPersianDigits("12.5 GB")).toBe("۱۲٫۵ GB");
    expect(toPersianDigits("1.2.3")).toBe("۱٫۲٫۳");
    expect(toPersianDigits("پایان.")).toBe("پایان.");
  });

  it("reads a number typed in any digit script as English digits without separators", () => {
    expect(normalizeNumberText("۱۵۰٬۰۰۰")).toBe("150000");
    expect(normalizeNumberText("١٢٣")).toBe("123");
    expect(normalizeNumberText("1,500 تومان")).toBe("1500");
    expect(digitsOnly("12ab۳")).toBe("123");
  });

  it("keeps one decimal point only when decimals are allowed", () => {
    expect(normalizeNumberText("۱٫۵", { decimal: true })).toBe("1.5");
    expect(normalizeNumberText("1.2.3", { decimal: true })).toBe("1.23");
    expect(normalizeNumberText("1.5")).toBe("15");
  });

  it("keeps a leading minus only when negatives are allowed", () => {
    expect(normalizeNumberText("−۵", { negative: true })).toBe("-5");
    expect(normalizeNumberText("-5")).toBe("5");
    expect(normalizeNumberText("5-5", { negative: true })).toBe("55");
  });

  it("turns the separators of a list of ids into single spaces when asked to", () => {
    expect(normalizeNumberText("۱۲۳,  ۴۵۶،۷۸۹", { keepSpaces: true })).toBe("123 456 789");
  });

  it("shows an id in Persian digits, never grouped", () => {
    expect(faId(1234567)).toBe("۱۲۳۴۵۶۷");
    expect(faId(null)).toBe("—");
  });
});
