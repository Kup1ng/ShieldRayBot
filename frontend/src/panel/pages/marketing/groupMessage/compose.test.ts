import { describe, expect, it } from "vitest";

import type { ButtonRow } from "../../messageButtons/types";
import { chooseSegment, initialAudience } from "./audience";
import { buildSendForm, buildTestForm, newRequestKey } from "./compose";
import { pageData, TOKEN } from "./testData";

const row = (patch: Partial<ButtonRow> = {}): ButtonRow => ({ key: 1, target: "shop", label: "تمدید", url: "", style: "primary", plan: "", ...patch });

describe("request key", () => {
  it("is 32 lowercase hex characters and differs between calls", () => {
    const first = newRequestKey();
    expect(first).toMatch(/^[0-9a-f]{32}$/);
    expect(newRequestKey()).not.toBe(first);
  });
});

describe("the send form", () => {
  const data = pageData();

  it("carries the text, the token and the audience, with no day or filter fields that do not apply", () => {
    const form = buildSendForm({ text: "سلام", token: TOKEN, audience: initialAudience(data.segment_groups), rows: [] }, data);
    expect([...form.keys()]).toEqual(["text", "request_token", "segment"]);
    expect(form.get("text")).toBe("سلام");
    expect(form.get("request_token")).toBe(TOKEN);
    expect(form.get("segment")).toBe("all");
  });

  it("adds the days, the plan, the wallet and the notice flag where they apply", () => {
    const audience = { ...chooseSegment(initialAudience(data.segment_groups), data.segment_groups, "expiring"), days: "7", planId: "11", minWallet: "20000", notice: true };
    const form = buildSendForm({ text: "x", token: TOKEN, audience, rows: [] }, { ...data, notice_allowed: true });
    expect(Object.fromEntries(form.entries())).toMatchObject({ segment: "expiring", days: "7", plan_id: "11", min_wallet: "20000", notice: "1" });
  });

  it("repeats the five button fields once per row, in row order", () => {
    const rows = [row({ key: 1 }), row({ key: 2, target: "link", label: "سایت", url: " https://example.com ", style: "" }), row({ key: 3, target: "plan", label: "", plan: "11", style: "danger" })];
    const form = buildSendForm({ text: "x", token: TOKEN, audience: initialAudience(data.segment_groups), rows }, data);
    expect(form.getAll("btn_target")).toEqual(["shop", "link", "plan"]);
    expect(form.getAll("btn_label")).toEqual(["تمدید", "سایت", ""]);
    expect(form.getAll("btn_url")).toEqual(["", "https://example.com", ""]);
    expect(form.getAll("btn_style")).toEqual(["primary", "", "danger"]);
    expect(form.getAll("btn_plan")).toEqual(["", "", "11"]);
  });

  it("sends share_buttons only when asked and only with a button to keep working", () => {
    const audience = initialAudience(data.segment_groups);
    expect(buildSendForm({ text: "x", token: TOKEN, audience, rows: [row()], share: true }, data).get("share_buttons")).toBe("1");
    expect(buildSendForm({ text: "x", token: TOKEN, audience, rows: [row()], share: false }, data).has("share_buttons")).toBe(false);
    expect(buildSendForm({ text: "x", token: TOKEN, audience, rows: [], share: true }, data).has("share_buttons")).toBe(false);
    expect(buildTestForm({ text: "x", rows: [row()], share: true }).get("share_buttons")).toBe("1");
    expect(buildTestForm({ text: "x", rows: [row()] }).has("share_buttons")).toBe(false);
  });
});
