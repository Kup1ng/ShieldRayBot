import { toast } from "@heroui/react";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { SetupData } from "../types";

const get = vi.fn();

vi.mock("../../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../../core/api")>();
  return { ...actual, panelGet: (path: string) => get(path) };
});

import { SetupWizard } from "./SetupWizard";

const DATA: SetupData = {
  step: 1,
  values: { username: "admin", bot_username: "", admin_ids: "", pg_base_url: "", pg_subscription_path: "/sub", pg_username: "", web_port: "9000", public_base_url: "", currency: "تومان" },
  has_bot_token: false,
  has_pg_password: false,
  has_pg_api_key: false,
  panel_url: "http://127.0.0.1:9000",
  finish_login_url: "http://127.0.0.1:9000/login",
  https_ready: false,
  bot_username: "",
  access_audit: null,
};

beforeEach(() => {
  get.mockReset();
  get.mockResolvedValue(DATA);
});

afterEach(() => {
  cleanup();
  toast.clear();
  window.history.replaceState(null, "", "/");
});

describe("setup wizard after a refused plain post", () => {
  it("shows the error the server redirected with and keeps the step in the address", async () => {
    window.history.replaceState(null, "", "/setup?step=1&err=" + encodeURIComponent("رمز عبور و تکرار آن یکسان نیستند."));
    render(<SetupWizard />);
    expect(await screen.findByText("رمز عبور و تکرار آن یکسان نیستند.")).toBeTruthy();
    await waitFor(() => expect(window.location.search).toBe("?step=1"));
    expect(await screen.findByText("۱ · مدیر پنل")).toBeTruthy();
  });

  it("does not show an internal English message from the address", async () => {
    window.history.replaceState(null, "", "/setup?step=1&err=Traceback");
    render(<SetupWizard />);
    await screen.findByText("۱ · مدیر پنل");
    expect(screen.queryByText("Traceback")).toBeNull();
  });
});
