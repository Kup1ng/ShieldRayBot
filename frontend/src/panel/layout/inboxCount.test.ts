import { describe, expect, it } from "vitest";

import { fa } from "../core/format";
import { inboxCountLabel } from "./inboxCount";

describe("inboxCountLabel", () => {
  it("shows the count in Persian digits and caps it at 99", () => {
    expect(inboxCountLabel(5)).toBe(fa(5));
    expect(inboxCountLabel(99)).toBe(fa(99));
    expect(inboxCountLabel(140)).toBe(`${fa(99)}+`);
  });
});
