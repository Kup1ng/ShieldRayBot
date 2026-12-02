import { describe, expect, it } from "vitest";

import { formFields, initialState, isDirty, isWideField } from "./logic";
import { unitLimits } from "./ThresholdField";
import type { SettingGroup } from "./types";

const group: SettingGroup = {
  name: "هشدار",
  caption: "",
  notice: null,
  fields: [
    {
      key: "user_alert_low_traffic_pct",
      label: "حجم کمتر از",
      kind: "threshold",
      help: "",
      options: [],
      value: "20",
      show_when: null,
      unit: { key: "user_alert_low_traffic_unit", value: "pct", options: [{ value: "pct", label: "درصد" }, { value: "gb", label: "گیگ" }] },
    },
  ],
};

describe("threshold field", () => {
  it("keeps the unit in the form and posts it beside the number", () => {
    const state = initialState([group]);
    expect(state.user_alert_low_traffic_unit).toBe("pct");
    expect(isDirty([group], state)).toBe(false);
    const changed = { ...state, user_alert_low_traffic_unit: "gb", user_alert_low_traffic_pct: "5" };
    expect(isDirty([group], changed)).toBe(true);
    expect(formFields([group], changed)).toEqual({ s_user_alert_low_traffic_pct: "5", s_user_alert_low_traffic_unit: "gb" });
  });

  it("takes a whole row so the number is never squeezed beside another field", () => {
    expect(isWideField(group.fields[0])).toBe(true);
  });

  it("bounds each unit the way the server clamps it", () => {
    expect(unitLimits("pct")).toEqual([1, 99]);
    expect(unitLimits("gb")).toEqual([1, 100000]);
    expect(unitLimits("day")).toEqual([1, 3650]);
    expect(unitLimits("anything")).toEqual([1, 99]);
  });
});
