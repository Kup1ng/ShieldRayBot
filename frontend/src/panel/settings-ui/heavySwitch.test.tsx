import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { SettingFieldView } from "./FieldView";
import type { SettingField } from "./types";
import type { FormModel } from "./useSettingsForm";

function field(extra: Partial<SettingField>): SettingField {
  return { key: "user_alert_low_enabled", label: "هشدار کمبود حجم و زمان", kind: "toggle", help: "به مشتری پیام می‌دهد.", options: [], value: true, show_when: null, ...extra };
}

function form(): FormModel {
  return { state: { user_alert_low_enabled: true }, set: () => undefined } as unknown as FormModel;
}

afterEach(cleanup);

describe("a heavy switch", () => {
  it("carries the «پر مصرف» tag and says what runs in the background, under its own help", () => {
    render(<SettingFieldView field={field({ heavy: "هر ۶ ساعت سرویس‌ها از پنل خوانده می‌شوند." })} env={{ form: form() }} />);
    const toggle = screen.getByRole("switch");
    expect(screen.getByText("پر مصرف")).toBeTruthy();
    expect(screen.getByText("به مشتری پیام می‌دهد.")).toBeTruthy();
    const description = toggle.getAttribute("aria-describedby") ?? "";
    expect(description).not.toBe("");
    const described = description.split(" ").map((id) => document.getElementById(id)?.textContent ?? "").join(" ");
    expect(described).toContain("هر ۶ ساعت سرویس‌ها از پنل خوانده می‌شوند.");
  });

  it("is not tagged when the switch is ordinary", () => {
    render(<SettingFieldView field={field({ heavy: null })} env={{ form: form() }} />);
    expect(screen.queryByText("پر مصرف")).toBeNull();
  });
});
