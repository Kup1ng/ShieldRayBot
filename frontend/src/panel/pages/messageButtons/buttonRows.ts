/** Draft rows of the message button editor: creating, loading a saved set, posting and previewing them. */

import type { ButtonEditorData, ButtonPreset, ButtonRow, ButtonTargetGroup, PreviewButton } from "./types";

export const TARGET_PLAN = "plan";
export const TARGET_LINK = "link";
/** The server's limits (app/services/message_buttons.py); it checks them again on every post. */
export const LABEL_MAX = 40;
export const URL_MAX = 256;
export const PRESET_NAME_MAX = 40;
/** Buttons per row of the Telegram preview. */
export const PREVIEW_PER_ROW = 2;

let lastKey = 0;

function nextKey(): number {
  lastKey += 1;
  return lastKey;
}

export function firstTarget(groups: readonly ButtonTargetGroup[]): string {
  return groups.find((group) => group.targets.length)?.targets[0]?.value ?? "";
}

export function targetLabel(groups: readonly ButtonTargetGroup[], value: string): string {
  for (const group of groups) {
    const found = group.targets.find((target) => target.value === value);
    if (found) return found.label;
  }
  return "";
}

/** A fresh row that already points at a valid screen, so a row never travels without a target. */
export function newButtonRow(groups: readonly ButtonTargetGroup[]): ButtonRow {
  return { key: nextKey(), target: firstTarget(groups), label: "", url: "", style: "", plan: "" };
}

/** The rows of a saved set (at most `max`); targets this sender can no longer use are left for the server to refuse. */
export function rowsFromPreset(preset: ButtonPreset, max: number): ButtonRow[] {
  return preset.buttons.slice(0, Math.max(0, max)).map((button) => ({
    key: nextKey(),
    target: button.target,
    label: button.label,
    url: button.url,
    style: button.style,
    plan: button.plan === null || button.plan === undefined ? "" : String(button.plan),
  }));
}

/**
 * The rows as the form's repeated `btn_*` fields. Every row sends all five fields, in order, so the server
 * pairs them by position; a link goes only with a «link» button and a plan only with a «plan» button.
 */
export function appendButtonFields(form: FormData, rows: readonly ButtonRow[]): void {
  for (const row of rows) {
    form.append("btn_target", row.target);
    form.append("btn_label", row.label.trim());
    form.append("btn_url", row.target === TARGET_LINK ? row.url.trim() : "");
    form.append("btn_style", row.style);
    form.append("btn_plan", row.target === TARGET_PLAN ? row.plan : "");
  }
}

export function chunk<T>(items: readonly T[], size: number): T[][] {
  const rows: T[][] = [];
  for (let index = 0; index < items.length; index += size) rows.push(items.slice(index, index + size));
  return rows;
}

/** The buttons under the message as Telegram lays them out: two per row; an empty label shows the target's name. */
export function previewRows(rows: readonly ButtonRow[], data: Pick<ButtonEditorData, "button_target_groups" | "button_styles">): PreviewButton[][] {
  const tones = new Map(data.button_styles.map((style) => [style.value, style.tone]));
  const buttons = rows.map<PreviewButton>((row) => ({
    key: row.key,
    label: row.label.trim() || targetLabel(data.button_target_groups, row.target) || "…",
    tone: tones.get(row.style) ?? "default",
  }));
  return chunk(buttons, PREVIEW_PER_ROW);
}

/** The server's editor data when it is complete; anything else means «no button editor», and the message goes as text only. */
export function isButtonEditorData(value: unknown): value is ButtonEditorData {
  const data = value as Partial<ButtonEditorData> | null;
  return Boolean(data) && Array.isArray(data?.button_target_groups) && Array.isArray(data?.button_styles) && Array.isArray(data?.button_presets) && typeof data?.button_max === "number";
}

/** A form of plain fields followed by the repeated `btn_*` rows. */
export function formWithButtons(fields: Readonly<Record<string, string>>, rows: readonly ButtonRow[]): FormData {
  const form = new FormData();
  for (const [name, value] of Object.entries(fields)) form.append(name, value);
  appendButtonFields(form, rows);
  return form;
}
