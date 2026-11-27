import { describe, expect, it } from "vitest";

import { SOLAR_ICONS } from "@/icons/solar-data";

import { audienceParams, chooseGroup, chooseSegment, findSegment, initialAudience, reachCount, segmentIcon, SEGMENT_ICONS } from "./audience";
import { pageData } from "./testData";
import type { AudienceDraft } from "./types";

const data = pageData();
const groups = data.segment_groups;

describe("audience draft", () => {
  it("starts on the first segment of the first group", () => {
    expect(initialAudience(groups)).toEqual({ group: "everyone", segment: "all", days: "", planId: "", minWallet: "", notice: false });
  });

  it("takes the day window of a card when it is chosen and keeps the filters", () => {
    const draft: AudienceDraft = { ...initialAudience(groups), planId: "11", minWallet: "5000" };
    const next = chooseSegment(draft, groups, "expiring");
    expect(next).toMatchObject({ segment: "expiring", days: "3", planId: "11", minWallet: "5000" });
    expect(chooseSegment(next, groups, "active").days).toBe("");
    expect(chooseSegment(next, groups, "missing")).toBe(next);
  });

  it("selects the first card of a group it switches to, unless the chosen card is already in it", () => {
    const start = initialAudience(groups);
    expect(chooseGroup(start, groups, "service")).toMatchObject({ group: "service", segment: "active" });
    const onExpiring = { ...chooseSegment(start, groups, "expiring"), group: "service" };
    expect(chooseGroup(onExpiring, groups, "service").segment).toBe("expiring");
    expect(chooseGroup(onExpiring, groups, "nope")).toBe(onExpiring);
  });

  it("finds a segment in any group", () => {
    expect(findSegment(groups, "expiring")?.days).toBe(3);
    expect(findSegment(groups, "zzz")).toBeNull();
  });
});

describe("audience fields", () => {
  const base = initialAudience(groups);

  it("sends only the segment for a segment with no day window and no filters set", () => {
    expect(audienceParams(base, data).toString()).toBe("segment=all");
  });

  it("sends the days only for a segment that has a day window", () => {
    const expiring = { ...chooseSegment(base, groups, "expiring"), days: "10" };
    expect(audienceParams(expiring, data).get("days")).toBe("10");
    const stale = { ...expiring, segment: "active" };
    expect(audienceParams(stale, data).has("days")).toBe(false);
  });

  it("sends the plan and the wallet only where filters apply", () => {
    const filtered = { ...base, planId: "11", minWallet: "5000" };
    expect(audienceParams(filtered, data).toString()).toBe("segment=all&plan_id=11&min_wallet=5000");
    const staffGroups = [{ key: "staff", label: "کادر", segments: [{ key: "admins", label: "ادمین‌ها", hint: "", days: 0, filters: false }] }];
    const staff = { ...filtered, segment: "admins" };
    expect(audienceParams(staff, { segment_groups: staffGroups, notice_allowed: true }).toString()).toBe("segment=admins");
  });

  it("sends the service-notice flag only when the server allows it", () => {
    const noticed = { ...base, notice: true };
    expect(audienceParams(noticed, data).has("notice")).toBe(false);
    expect(audienceParams(noticed, { ...data, notice_allowed: true }).get("notice")).toBe("1");
    expect(audienceParams(base, { ...data, notice_allowed: true }).has("notice")).toBe(false);
  });

  it("leaves a blank field out", () => {
    const draft = { ...chooseSegment(base, groups, "expiring"), days: " ", planId: " ", minWallet: "" };
    expect(audienceParams(draft, data).toString()).toBe("segment=expiring");
  });
});

describe("reach", () => {
  it("is capped by a shop's recipient limit", () => {
    expect(reachCount(8000, 5000)).toBe(5000);
    expect(reachCount(40, 5000)).toBe(40);
    expect(reachCount(8000, null)).toBe(8000);
  });
});

describe("segment icons", () => {
  it("are all bundled Solar icons, and an unknown segment gets the generic one", () => {
    for (const name of Object.values(SEGMENT_ICONS)) expect(SOLAR_ICONS[name], name).toBeTruthy();
    expect(SOLAR_ICONS[segmentIcon("something_new")]).toBeTruthy();
  });
});
