import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const action = vi.fn();

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelAction: (path: string, fields: unknown) => action(path, fields) };
});

import { WebhookHealthCard } from "./WebhookHealthCard";
import type { WebhookHealth } from "./types";

const OK: WebhookHealth = { ok: true, text: "وب‌هوک فعال است", mode: "webhook", pending_updates: 3, checked_at: "2026-12-01T10:00:00Z" };

beforeEach(() => {
  action.mockReset();
  action.mockResolvedValue({ ok: true, message: "" });
});
afterEach(cleanup);

describe("webhook health card", () => {
  it("says the check has not run yet", () => {
    render(<WebhookHealthCard health={null} checkMinutes={5} reload={() => undefined} />);
    expect(screen.getByText("هنوز بررسی انجام نشده است.")).toBeTruthy();
    expect(screen.getByText(/هر ۵ دقیقه/)).toBeTruthy();
  });

  it("shows a healthy result with the mode and the pending count", () => {
    render(<WebhookHealthCard health={OK} checkMinutes={5} reload={() => undefined} />);
    expect(screen.getByText("وب‌هوک فعال است")).toBeTruthy();
    expect(screen.getByText("تحویل سالم است")).toBeTruthy();
    expect(screen.getByText("Webhook")).toBeTruthy();
    expect(screen.getByText("۳")).toBeTruthy();
  });

  it("shows a failed result in the danger tone", () => {
    render(<WebhookHealthCard health={{ ...OK, ok: false, text: "تلگرام به آدرس نمی‌رسد", mode: "polling" }} checkMinutes={10} reload={() => undefined} />);
    expect(screen.getByText("مشکل در تحویل")).toBeTruthy();
    expect(screen.getByText("تلگرام به آدرس نمی‌رسد")).toBeTruthy();
    expect(screen.getByText("Long Polling")).toBeTruthy();
  });

  it("runs the check and refreshes the tab", async () => {
    const reload = vi.fn();
    render(<WebhookHealthCard health={OK} checkMinutes={5} reload={reload} />);
    await userEvent.setup().click(screen.getByRole("button", { name: "بررسی همین حالا" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/settings/bot/webhook-check", {}));
    await waitFor(() => expect(reload).toHaveBeenCalled());
  });
});
