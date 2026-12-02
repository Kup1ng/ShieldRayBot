import { toast } from "@heroui/react";
import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppToastProvider } from "@/components/feedback/AppToast";

const get = vi.fn();
const action = vi.fn();
const ask = vi.fn();
const restart = { waiting: false, note: "سرویس در حال راه‌اندازی است", baseline: vi.fn(), begin: vi.fn(), onBack: null as null | (() => void) };

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelGet: (path: string) => get(path), panelAction: (path: string, fields: unknown) => action(path, fields) };
});
vi.mock("../../core/confirm", () => ({ confirm: (message: string, options: unknown) => ask(message, options) }));
vi.mock("../../layout/PanelShell", () => ({ PanelShell: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
vi.mock("../system/useServiceRestart", () => ({
  useServiceRestart: (onBack: () => void) => {
    restart.onBack = onBack;
    return { waiting: restart.waiting, note: restart.note, baseline: restart.baseline, begin: restart.begin };
  },
}));

import { MaintenancePage } from "./MaintenancePage";
import { summaryText } from "./StatusLines";
import { SystemHealthPage } from "./SystemHealthPage";
import { ToolsPage } from "./ToolsPage";
import type { HealthData, MaintenanceData, StatusLine, ToolsData } from "./types";

function line(patch: Partial<StatusLine> & Pick<StatusLine, "key" | "label">): StatusLine {
  return {
    icon: "solar:server-square-bold",
    tone: "ok",
    tone_label: "عادی",
    summary: "",
    href: "",
    action: "",
    confirm: "",
    confirm_title: "",
    confirm_label: "",
    confirm_phrase: "",
    ...patch,
  };
}

const RERUN = line({
  key: "stuck-sync",
  label: "همگام‌سازی سرویس‌ها",
  tone: "warn",
  tone_label: "هشدار",
  summary: "گیرکرده از ۲۰ دقیقه پیش",
  action: "/tools/health/rerun/sync",
  confirm: "کار دوباره اجرا می‌شود.",
  confirm_title: "اجرای دوباره؟",
  confirm_label: "اجرا کن",
});

const HEALTH: HealthData = {
  groups: [
    {
      label: "سامانه",
      items: [
        line({ key: "db", label: "پایگاه داده", summary: "پاسخ در 12 میلی‌ثانیه" }),
        line({ key: "disk", label: "دیسک", tone: "err", tone_label: "خطا", summary: "۹۵٪ پر است", href: "/settings?tab=backup" }),
        line({ key: "ssl", label: "گواهی SSL", tone: "neutral", tone_label: "بدون داده", summary: "ثبت نشده" }),
      ],
    },
    { label: "کارهای گیرکرده", items: [RERUN] },
  ],
};

const RESTART = line({
  key: "restart",
  label: "راه‌اندازی مجدد پنل",
  tone: "",
  tone_label: "",
  summary: "چند ثانیه قطع می‌شود",
  action: "/tools/maintenance/restart",
  confirm: "پنل چند ثانیه در دسترس نیست.",
  confirm_title: "راه‌اندازی مجدد؟",
  confirm_label: "راه‌اندازی کن",
});
const REPAIR = line({
  key: "repair",
  label: "تعمیر نصب",
  tone: "",
  tone_label: "",
  action: "/tools/maintenance/repair",
  confirm: "فایل‌های نصب دوباره ساخته می‌شوند.",
  confirm_title: "تعمیر نصب",
  confirm_label: "تعمیر کن",
  confirm_phrase: "REPAIR",
});

function maintenance(patch: Partial<MaintenanceData> = {}): MaintenanceData {
  return { busy: false, groups: [{ label: "ابزارها", items: [RESTART, REPAIR] }], ...patch };
}

beforeEach(() => {
  get.mockReset();
  action.mockReset();
  ask.mockReset();
  restart.baseline.mockReset();
  restart.begin.mockReset();
  restart.waiting = false;
  ask.mockResolvedValue(true);
  action.mockResolvedValue({ ok: true, message: "انجام شد" });
  restart.baseline.mockResolvedValue("boot-1");
});

afterEach(() => {
  cleanup();
  toast.clear();
  vi.restoreAllMocks();
});

function mount(node: React.ReactNode) {
  return render(
    <>
      <AppToastProvider />
      {node}
    </>,
  );
}

describe("tools list", () => {
  const data: ToolsData = {
    sections: [
      {
        label: "پاکسازی",
        rows: [
          { key: "cleanup", label: "پاکسازی سرویس‌ها", href: "/service-cleanup", description: "حذف سرویس‌های منقضی", icon: "solar:trash-bin-trash-linear" },
          { key: "evil", label: "ردیف ناامن", href: "https://evil.example/x", description: "", icon: "solar:trash-bin-trash-linear" },
        ],
      },
      { label: "سیستم", rows: [{ key: "health", label: "سلامت سیستم", href: "/tools/health", description: "وضعیت سرور", icon: "solar:heart-pulse-bold" }] },
    ],
  };

  it("renders the server's rows as links under their group heading and drops an off-site link", async () => {
    get.mockResolvedValue(data);
    mount(<ToolsPage />);
    const cleanup = await screen.findByRole("link", { name: /پاکسازی سرویس‌ها/ });
    expect(cleanup.getAttribute("href")).toBe("/service-cleanup");
    expect(screen.getByRole("link", { name: /سلامت سیستم/ }).getAttribute("href")).toBe("/tools/health");
    expect(screen.getByRole("heading", { name: "پاکسازی" })).toBeTruthy();
    expect(screen.queryByText("ردیف ناامن")).toBeNull();
    expect(get).toHaveBeenCalledWith("/api/panel/tools");
  });

  it("shows the error state when the server refuses", async () => {
    get.mockRejectedValue(new Error("دسترسی شما به ابزارها باز نیست."));
    mount(<ToolsPage />);
    expect(await screen.findByText("بارگذاری انجام نشد")).toBeTruthy();
    expect(screen.getByText("دسترسی شما به ابزارها باز نیست.")).toBeTruthy();
  });

  it("says so when no row is left to show", async () => {
    get.mockResolvedValue({ sections: [] });
    mount(<ToolsPage />);
    expect(await screen.findByText("ابزاری برای نمایش نیست")).toBeTruthy();
  });
});

describe("system health page", () => {
  it("draws the tone chips with the server's words and shows digits in Persian", async () => {
    get.mockResolvedValue(HEALTH);
    mount(<SystemHealthPage />);
    expect(await screen.findByText("پایگاه داده")).toBeTruthy();
    expect(screen.getByText("خطا")).toBeTruthy();
    expect(screen.getByText("بدون داده")).toBeTruthy();
    expect(screen.getAllByText("عادی")).toHaveLength(1);
    expect(screen.getByText("هشدار")).toBeTruthy();
    expect(screen.getByText(/پاسخ در ۱۲ میلی‌ثانیه/)).toBeTruthy();
    expect(get).toHaveBeenCalledWith("/api/panel/tools/health");
  });

  it("makes a line with an href a link, and a line with neither no button at all", async () => {
    get.mockResolvedValue(HEALTH);
    mount(<SystemHealthPage />);
    const disk = await screen.findByRole("link", { name: /دیسک/ });
    expect(disk.getAttribute("href")).toBe("/settings?tab=backup");
    expect(screen.queryByRole("button", { name: /پایگاه داده/ })).toBeNull();
    expect(screen.queryByRole("link", { name: /پایگاه داده/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /گواهی SSL/ })).toBeNull();
  });

  it("offers a way back to the list and a refresh that reads the data again", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(HEALTH);
    mount(<SystemHealthPage />);
    await screen.findByText("پایگاه داده");
    expect(screen.getByRole("button", { name: "ابزار و پاکسازی" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "تازه‌سازی" }));
    await waitFor(() => expect(get).toHaveBeenCalledTimes(2));
  });

  it("asks with the server's text, posts the line's action and reloads", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(HEALTH);
    mount(<SystemHealthPage />);
    await user.click(await screen.findByRole("button", { name: /همگام‌سازی سرویس‌ها/ }));
    expect(ask).toHaveBeenCalledWith("اجرای دوباره؟", expect.objectContaining({ description: "کار دوباره اجرا می‌شود.", confirmLabel: "اجرا کن" }));
    await waitFor(() => expect(action).toHaveBeenCalledWith("/tools/health/rerun/sync", {}));
    await waitFor(() => expect(get).toHaveBeenCalledTimes(2));
  });

  it("does not post when the confirmation is declined", async () => {
    const user = userEvent.setup();
    ask.mockResolvedValue(false);
    get.mockResolvedValue(HEALTH);
    mount(<SystemHealthPage />);
    await user.click(await screen.findByRole("button", { name: /همگام‌سازی سرویس‌ها/ }));
    await waitFor(() => expect(ask).toHaveBeenCalled());
    expect(action).not.toHaveBeenCalled();
    expect(get).toHaveBeenCalledTimes(1);
  });

  it("shows the error state when the server answers with an error", async () => {
    get.mockRejectedValue(new Error("فقط مالک می‌تواند این صفحه را ببیند."));
    mount(<SystemHealthPage />);
    expect(await screen.findByText("فقط مالک می‌تواند این صفحه را ببیند.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /همگام‌سازی/ })).toBeNull();
  });
});

describe("maintenance page", () => {
  it("renders a tool line with no state without a chip", async () => {
    get.mockResolvedValue(maintenance());
    mount(<MaintenancePage />);
    const repair = await screen.findByRole("button", { name: /تعمیر نصب/ });
    expect(within(repair).queryByText("عادی")).toBeNull();
    expect(get).toHaveBeenCalledWith("/api/panel/tools/maintenance");
  });

  it("keeps the typed-word dialog's submit disabled until the word matches, then posts it", async () => {
    const user = userEvent.setup();
    get.mockResolvedValue(maintenance());
    mount(<MaintenancePage />);
    await user.click(await screen.findByRole("button", { name: /تعمیر نصب/ }));
    const dialog = await screen.findByRole("dialog");
    expect(ask).not.toHaveBeenCalled();
    expect(within(dialog).getByText("فایل‌های نصب دوباره ساخته می‌شوند.")).toBeTruthy();
    const submit = within(dialog).getByRole("button", { name: "تعمیر کن" });
    const isDisabled = () => submit.hasAttribute("disabled") || submit.getAttribute("aria-disabled") === "true";
    const input = within(dialog).getByLabelText("برای تأیید بنویسید: REPAIR");
    expect(isDisabled()).toBe(true);
    await user.type(input, "repair");
    expect(isDisabled()).toBe(true);
    await user.clear(input);
    await user.type(input, "REPAI");
    expect(isDisabled()).toBe(true);
    await user.type(input, "R");
    expect(isDisabled()).toBe(false);
    expect(action).not.toHaveBeenCalled();
    await user.click(submit);
    await waitFor(() => expect(action).toHaveBeenCalledWith("/tools/maintenance/repair", { confirm_phrase: "REPAIR" }));
  });

  it("keeps the dialog open when the server refuses the word", async () => {
    const user = userEvent.setup();
    action.mockResolvedValue({ ok: false, message: "عبارت تأیید درست نیست." });
    get.mockResolvedValue(maintenance());
    mount(<MaintenancePage />);
    await user.click(await screen.findByRole("button", { name: /تعمیر نصب/ }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("برای تأیید بنویسید: REPAIR"), "REPAIR");
    await user.click(within(dialog).getByRole("button", { name: "تعمیر کن" }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    expect(await screen.findByRole("dialog")).toBeTruthy();
  });

  it("reads the baseline before the restart is posted and follows the restart afterwards", async () => {
    const user = userEvent.setup();
    const order: string[] = [];
    restart.baseline.mockImplementation(async () => {
      order.push("baseline");
      return "boot-1";
    });
    action.mockImplementation(async () => {
      order.push("post");
      return { ok: true, message: "" };
    });
    get.mockResolvedValue(maintenance());
    mount(<MaintenancePage />);
    await user.click(await screen.findByRole("button", { name: /راه‌اندازی مجدد پنل/ }));
    await waitFor(() => expect(restart.begin).toHaveBeenCalledWith("boot-1"));
    expect(order).toEqual(["baseline", "post"]);
    expect(action).toHaveBeenCalledWith("/tools/maintenance/restart", {});
  });

  it("does not follow a restart that was not accepted", async () => {
    const user = userEvent.setup();
    ask.mockResolvedValue(false);
    get.mockResolvedValue(maintenance());
    mount(<MaintenancePage />);
    await user.click(await screen.findByRole("button", { name: /راه‌اندازی مجدد پنل/ }));
    await waitFor(() => expect(ask).toHaveBeenCalled());
    expect(action).not.toHaveBeenCalled();
    expect(restart.begin).not.toHaveBeenCalled();
  });

  it("shows the restart note and blocks every line while the service restarts, then reloads when it is back", async () => {
    restart.waiting = true;
    get.mockResolvedValue(maintenance());
    mount(<MaintenancePage />);
    expect(await screen.findByText("سرویس در حال راه‌اندازی است")).toBeTruthy();
    const button = screen.getByRole("button", { name: /تعمیر نصب/ }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    act(() => restart.onBack?.());
    await waitFor(() => expect(get).toHaveBeenCalledTimes(2));
  });

  it("re-reads every 5 seconds while a tool is busy and stops once it is not", async () => {
    const real = window.setInterval.bind(window);
    const timers: Array<{ id: number; tick: () => void }> = [];
    vi.spyOn(window, "setInterval").mockImplementation(((tick: () => void, ms?: number) => {
      if (ms !== 5000) return real(tick, ms);
      const id = timers.length + 1000;
      timers.push({ id, tick });
      return id;
    }) as typeof window.setInterval);
    const cleared: number[] = [];
    const realClear = window.clearInterval.bind(window);
    vi.spyOn(window, "clearInterval").mockImplementation(((id?: number) => {
      cleared.push(Number(id));
      realClear(id);
    }) as typeof window.clearInterval);

    get.mockResolvedValue(maintenance({ busy: true }));
    mount(<MaintenancePage />);
    expect(await screen.findByText(/یک ابزار در پس‌زمینه در حال اجراست/)).toBeTruthy();
    await waitFor(() => expect(timers).toHaveLength(1));
    expect(get).toHaveBeenCalledTimes(1);

    get.mockResolvedValue(maintenance({ busy: false }));
    act(() => timers[0].tick());
    await waitFor(() => expect(get).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(screen.queryByText(/یک ابزار در پس‌زمینه در حال اجراست/)).toBeNull());
    expect(cleared).toContain(timers[0].id);
  });

  it("does not poll while nothing is busy", async () => {
    const spy = vi.spyOn(window, "setInterval");
    get.mockResolvedValue(maintenance({ busy: false }));
    mount(<MaintenancePage />);
    await screen.findByRole("button", { name: /تعمیر نصب/ });
    expect(spy.mock.calls.filter(([, ms]) => ms === 5000)).toHaveLength(0);
  });

  it("shows the error state when the server answers with an error", async () => {
    get.mockRejectedValue(new Error("فقط مالک می‌تواند این صفحه را ببیند."));
    mount(<MaintenancePage />);
    expect(await screen.findByText("بارگذاری انجام نشد")).toBeTruthy();
  });
});

describe("summary text", () => {
  it("turns digits Persian and keeps versions and Latin names left to right", () => {
    const parts = summaryText("نسخه 0.7.3 با PostgreSQL، 12 مورد");
    const { container } = render(<p>{parts}</p>);
    expect(container.textContent).toBe("نسخه 0.7.3 با PostgreSQL، ۱۲ مورد");
    expect(Array.from(container.querySelectorAll("bdi")).map((el) => el.textContent)).toEqual(["0.7.3", "PostgreSQL"]);
  });
});
