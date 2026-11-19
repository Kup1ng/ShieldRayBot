import { describe, expect, it } from "vitest";

import { serviceTone } from "./ServiceDot";
import type { ServiceRow } from "./types";

const row = (extra: Partial<ServiceRow>): ServiceRow => ({ id: 1, status: "active", expire_days: 20, traffic_pct: 10, ...extra });

describe("service status dot", () => {
  it("is green for an active service with time and volume to spare", () => {
    expect(serviceTone(row({}))).toBe("success");
    expect(serviceTone(row({ expire_days: null, traffic_pct: null }))).toBe("success");
  });

  it("is yellow when time or volume is running out, or both", () => {
    expect(serviceTone(row({ expire_days: 3 }))).toBe("warning");
    expect(serviceTone(row({ traffic_pct: 80 }))).toBe("warning");
    expect(serviceTone(row({ expire_days: 2, traffic_pct: 95 }))).toBe("warning");
  });

  it("is red when time or volume has run out, or both", () => {
    expect(serviceTone(row({ status: "expired" }))).toBe("danger");
    expect(serviceTone(row({ status: "limited" }))).toBe("danger");
    expect(serviceTone(row({ traffic_pct: 100 }))).toBe("danger");
    expect(serviceTone(row({ expire_days: 0 }))).toBe("danger");
    expect(serviceTone(row({ is_cancelled: true }))).toBe("danger");
  });

  it("stays grey when the panel reported nothing", () => {
    expect(serviceTone(row({ status: "—", expire_days: null, traffic_pct: null }))).toBe("default");
  });
});
