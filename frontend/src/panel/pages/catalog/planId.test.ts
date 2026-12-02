import { describe, expect, it } from "vitest";

import { planIdFromPath } from "./PlanEditPages";

describe("plan id from the address", () => {
  it("reads the id of a sales plan", () => {
    expect(planIdFromPath("/plans/12/edit")).toBe(12);
  });

  it("refuses anything that is not exactly an edit address", () => {
    expect(planIdFromPath("")).toBeNull();
    expect(planIdFromPath("/plans/edit")).toBeNull();
    expect(planIdFromPath("/plans/12/edit/x")).toBeNull();
    expect(planIdFromPath("/plans/../edit")).toBeNull();
    expect(planIdFromPath("/resellers/plans/7/edit")).toBeNull();
  });
});
