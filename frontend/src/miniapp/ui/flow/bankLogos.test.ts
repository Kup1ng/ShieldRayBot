import { existsSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { BANK_KEYS, bankLogo } from "./bankLogos";

const PUBLIC_BANKS = join(__dirname, "../../../../public/banks");

describe("bank logo by card number", () => {
  it("finds the issuing bank from the first six digits, however the number is written", () => {
    expect(bankLogo("6104337712345678")?.key).toBe("mellat");
    expect(bankLogo("6037 9911 1111 1111")?.key).toBe("melli");
    expect(bankLogo("۵۰۲۲۲۹۱۱۱۱۱۱۱۱۱۱")?.key).toBe("pasargad");
    expect(bankLogo("6219-8611-1111-1111")?.name).toBe("بانک سامان");
    expect(bankLogo("6273531111111111")?.src).toMatch(/\/banks\/tejarat\.png$/);
  });

  it("knows every prefix of a bank that issues under several", () => {
    for (const number of ["6221061111111111", "6391941111111111", "6278841111111111"]) expect(bankLogo(number)?.key).toBe("parsian");
  });

  it("returns nothing for a card from an unknown bank or a short number", () => {
    expect(bankLogo("1234567812345678")).toBeNull();
    expect(bankLogo("6104")).toBeNull();
    expect(bankLogo("")).toBeNull();
  });

  it("has a logo file for every bank it names", () => {
    for (const key of BANK_KEYS) expect(existsSync(join(PUBLIC_BANKS, `${key}.png`)), key).toBe(true);
  });
});
