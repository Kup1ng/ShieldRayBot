import { describe, expect, it } from "vitest";

import { pageData } from "../marketing/groupMessage/testData";
import { appendButtonFields, chunk, firstTarget, formWithButtons, isButtonEditorData, newButtonRow, previewRows, rowsFromPreset, targetLabel } from "./buttonRows";
import type { ButtonRow } from "./types";

const data = pageData();
const row = (patch: Partial<ButtonRow> = {}): ButtonRow => ({ key: 1, target: "shop", label: "", url: "", style: "", plan: "", ...patch });

describe("new rows", () => {
  it("point at the first screen so a row never travels without a target", () => {
    expect(firstTarget(data.button_target_groups)).toBe("shop");
    expect(newButtonRow(data.button_target_groups)).toMatchObject({ target: "shop", label: "", url: "", style: "", plan: "" });
    expect(newButtonRow(data.button_target_groups).key).not.toBe(newButtonRow(data.button_target_groups).key);
    expect(firstTarget([])).toBe("");
  });

  it("know the label of a target in any group", () => {
    expect(targetLabel(data.button_target_groups, "wallet")).toBe("کیف پول");
    expect(targetLabel(data.button_target_groups, "zzz")).toBe("");
  });
});

describe("loading a saved set", () => {
  const preset = { id: 1, name: "ست", buttons: [1, 2, 3, 4, 5].map((n) => ({ target: "plan", label: `دکمه ${n}`, url: "", style: "danger", plan: n === 1 ? 11 : null })) };

  it("fills the rows from the set, with fresh keys and the plan as text", () => {
    const rows = rowsFromPreset(preset, 10);
    expect(rows.map((item) => item.label)).toEqual(["دکمه 1", "دکمه 2", "دکمه 3", "دکمه 4", "دکمه 5"]);
    expect(rows[0]).toMatchObject({ target: "plan", style: "danger", plan: "11" });
    expect(rows[1]!.plan).toBe("");
    expect(new Set(rows.map((item) => item.key)).size).toBe(5);
  });

  it("never loads more buttons than a message may carry", () => {
    expect(rowsFromPreset(preset, 4)).toHaveLength(4);
    expect(rowsFromPreset(preset, 0)).toEqual([]);
  });
});

describe("button fields", () => {
  it("send all five fields for every row, with a link only on a link button and a plan only on a plan button", () => {
    const form = new FormData();
    appendButtonFields(form, [
      row({ target: "shop", url: "https://stale.example", plan: "11" }),
      row({ target: "link", label: " سایت ", url: " https://example.com " }),
      row({ target: "plan", plan: "11" }),
    ]);
    expect(form.getAll("btn_target")).toEqual(["shop", "link", "plan"]);
    expect(form.getAll("btn_label")).toEqual(["", "سایت", ""]);
    expect(form.getAll("btn_url")).toEqual(["", "https://example.com", ""]);
    expect(form.getAll("btn_plan")).toEqual(["", "", "11"]);
    expect(form.getAll("btn_style")).toHaveLength(3);
  });

  it("sends nothing for no rows", () => {
    const form = new FormData();
    appendButtonFields(form, []);
    expect([...form.keys()]).toEqual([]);
  });

  it("follow the plain fields in a combined form", () => {
    const form = formWithButtons({ body: "سلام", return_page: "users" }, [row({ target: "renew", label: "تمدید" })]);
    expect([...form.keys()]).toEqual(["body", "return_page", "btn_target", "btn_label", "btn_url", "btn_style", "btn_plan"]);
    expect(form.get("btn_target")).toBe("renew");
  });
});

describe("the Telegram preview rows", () => {
  it("lay the buttons two to a row, the last row holding the remainder", () => {
    const rows = [1, 2, 3, 4, 5].map((n) => row({ key: n, label: `ب${n}` }));
    const lines = previewRows(rows, data);
    expect(lines.map((line) => line.map((button) => button.label))).toEqual([["ب1", "ب2"], ["ب3", "ب4"], ["ب5"]]);
  });

  it("show the target's name for an empty label and the colour's tone", () => {
    const [line] = previewRows([row({ key: 1, target: "wallet" }), row({ key: 2, label: "حذف", style: "danger" })], data);
    expect(line!.map((button) => button.label)).toEqual(["کیف پول", "حذف"]);
    expect(line!.map((button) => button.tone)).toEqual(["default", "danger"]);
  });

  it("draw nothing without buttons", () => {
    expect(previewRows([], data)).toEqual([]);
    expect(chunk([], 2)).toEqual([]);
  });
});

describe("editor data check", () => {
  it("accepts the server's editor data and refuses anything else", () => {
    expect(isButtonEditorData(data)).toBe(true);
    expect(isButtonEditorData(null)).toBe(false);
    expect(isButtonEditorData({ user: { id: 7 } })).toBe(false);
    expect(isButtonEditorData({ ...data, button_max: "4" })).toBe(false);
  });
});
