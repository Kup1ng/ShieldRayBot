import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { SettingFieldView } from "./FieldView";
import type { SettingField } from "./types";
import type { FormModel } from "./useSettingsForm";

const RISK = "هر کس به این گفتگو دسترسی پیدا کند، کنترل کامل پنل و ربات را به دست می‌گیرد.";

function field(extra: Partial<SettingField>): SettingField {
  return { key: "backup_telegram_allow_env", label: "تأیید ریسک: ارسال بکاپ همراه .env", kind: "toggle", help: "خاموش: به تلگرام نمی‌رود.", options: [], value: false, show_when: null, ...extra };
}

function form(): FormModel {
  return { state: { backup_telegram_allow_env: false }, set: () => undefined } as unknown as FormModel;
}

afterEach(cleanup);

describe("a risk switch", () => {
  it("states the risk in danger text and links it to the switch", () => {
    render(<SettingFieldView field={field({ risk_note: RISK })} env={{ form: form() }} />);
    const note = screen.getByText(RISK);
    expect(note.className).toContain("text-danger");
    const toggle = screen.getByRole("switch");
    const described = (toggle.getAttribute("aria-describedby") ?? "").split(" ").map((id) => document.getElementById(id)?.textContent ?? "").join(" ");
    expect(described).toContain(RISK);
    expect(described).toContain("خاموش: به تلگرام نمی‌رود.");
  });

  it("is an ordinary switch without a note", () => {
    render(<SettingFieldView field={field({ risk_note: null })} env={{ form: form() }} />);
    expect(screen.queryByText(RISK)).toBeNull();
  });
});
