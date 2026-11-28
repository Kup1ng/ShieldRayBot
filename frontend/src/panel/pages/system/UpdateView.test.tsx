import { toast } from "@heroui/react";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppToastProvider } from "@/components/feedback/AppToast";

const get = vi.fn();
const json = vi.fn();

vi.mock("../../core/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../core/api")>();
  return { ...actual, panelGet: (path: string) => get(path), panelJson: (path: string, body: unknown) => json(path, body) };
});
vi.mock("../../core/session", () => ({ usePanelSession: () => ({ session: {}, refresh: async () => {} }) }));

import type { ChangelogItem, UpdatePayload } from "./types";
import { UpdateView } from "./UpdateView";

const IDLE = { state: "idle", percent: 0, step: "", step_key: "", message: "", error: null, safety_id: null, awaiting_restart: false, restart_required: false, pre_boot_id: null };

const item = (text: string, extra: Partial<ChangelogItem> = {}): ChangelogItem => ({ topic: "", text, refs: [], tone: "topic", ...extra });

function payload(over: Partial<UpdatePayload> = {}): UpdatePayload {
  return {
    local_version: "1.0.0",
    remote_version: "1.1.0",
    checked: true,
    update_available: true,
    label: "",
    channel: "main",
    channel_label: "پایدار",
    channels: [
      { id: "main", label: "پایدار" },
      { id: "dev", label: "توسعه" },
    ],
    deployed_channel_label: "پایدار",
    migration: { blocked: false, tone: "ok", label: "", message: "" },
    can_start: true,
    changelog: { title: "تغییرات نسخهٔ ۱.۱.۰", blocks: [{ version: "1.1.0", items: [item("رفع اشکال بکاپ")] }], has_notes: true, total: 1 },
    check_message: "",
    check_tone: "warn",
    status: { ...IDLE },
    steps: [{ key: "prepare", label: "آماده‌سازی" }],
    ...over,
  };
}

const NO_NOTES = { title: "تغییرات", blocks: [], has_notes: false, total: 0 };
const UP_TO_DATE = { update_available: false, can_start: false, remote_version: "1.0.0", changelog: NO_NOTES };

function serve(data: UpdatePayload, extra: Record<string, unknown> = {}) {
  get.mockImplementation(async (path: string) => {
    if (path.startsWith("/api/panel/system/update")) return data;
    if (path in extra) return extra[path];
    throw new Error(`unexpected GET ${path}`);
  });
}

function mount() {
  return render(
    <>
      <AppToastProvider />
      <UpdateView />
    </>,
  );
}

beforeEach(() => {
  get.mockReset();
  json.mockReset();
  window.history.replaceState(null, "", "/settings?tab=update");
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      throw new TypeError("offline in tests");
    }),
  );
});

afterEach(() => {
  cleanup();
  toast.clear();
  vi.unstubAllGlobals();
});

describe("version card", () => {
  it("shows old and new versions and the install button while an update waits", async () => {
    serve(payload());
    mount();
    expect(await screen.findByRole("button", { name: "نصب v1.1.0" })).toBeTruthy();
    expect(screen.getAllByText("v1.0.0").length).toBeGreaterThan(0);
    expect(screen.getAllByText("v1.1.0").length).toBeGreaterThan(0);
    expect(screen.getByText("آپدیت کانال پایدار آماده است")).toBeTruthy();
  });

  it("shows only the installed version and no install button when up to date", async () => {
    serve(payload(UP_TO_DATE));
    mount();
    await screen.findByText("آخرین نسخه کانال پایدار");
    expect(screen.getAllByText("v1.0.0")).toHaveLength(1);
    expect(screen.queryByText("v1.1.0")).toBeNull();
    expect(screen.queryByRole("button", { name: /^(نصب|شروع|تلاش)/ })).toBeNull();
  });

  it("writes only a failed check as a notice", async () => {
    serve(payload({ ...UP_TO_DATE, checked: false, label: "", check_message: "بررسی آپدیت ناموفق" }));
    mount();
    expect(await screen.findByText("بررسی آپدیت ناموفق")).toBeTruthy();
  });

  it("does not repeat the state in a notice when the check succeeded", async () => {
    serve(payload({ check_message: "برای کانال پایدار آپدیت جدید هست: 1.0.0 → 1.1.0" }));
    mount();
    await screen.findByRole("button", { name: "نصب v1.1.0" });
    expect(screen.queryByText(/آپدیت جدید هست/)).toBeNull();
  });

  it("disables the install button and the channel while the migration check blocks", async () => {
    serve(payload({ changelog: NO_NOTES, migration: { blocked: true, tone: "err", label: "ناسازگار", message: "مایگریشن کانال مقصد ناسازگار است" } }));
    mount();
    const start = await screen.findByRole("button", { name: "آپدیت بلاک شد" });
    expect(start.hasAttribute("disabled")).toBe(true);
    expect(screen.getByText("مایگریشن کانال مقصد ناسازگار است")).toBeTruthy();
    expect(screen.queryByText("v1.1.0")).toBeNull();
  });

  it("shows the job's versions and progress while it runs and locks the controls", async () => {
    serve(payload(), { "/update/status": { ...IDLE, state: "running", percent: 20, step: "پشتیبان‌گیری", step_key: "backup", message: "در حال پشتیبان‌گیری", from_version: "1.0.0", to_version: "1.1.0" } });
    json.mockResolvedValue({ ok: true, status: { ...IDLE, state: "running" } });
    const ui = userEvent.setup();
    mount();
    await ui.click(await screen.findByRole("button", { name: "نصب v1.1.0" }));
    await waitFor(() => expect(json).toHaveBeenCalledWith("/update/start", { target: "1.1.0", force: false }));
    expect(await screen.findByRole("progressbar")).toBeTruthy();
    expect(screen.getByRole("button", { name: "در حال اجرا…" }).hasAttribute("disabled")).toBe(true);
    expect(screen.getByRole("radio", { name: "توسعه" }).hasAttribute("disabled")).toBe(true);
    expect(screen.getByRole("button", { name: "بررسی دوباره" }).hasAttribute("disabled")).toBe(true);
  });

  it("offers a retry after a failed run, posting it as forced", async () => {
    serve(payload({ can_start: false, status: { ...IDLE, state: "error", message: "پشتیبان‌گیری شکست خورد" } }), { "/update/status": { ...IDLE, state: "error", message: "پشتیبان‌گیری شکست خورد" } });
    json.mockResolvedValue({ ok: true, status: { ...IDLE, state: "running" } });
    const ui = userEvent.setup();
    mount();
    await screen.findByText("آپدیت ناموفق");
    await ui.click(await screen.findByRole("button", { name: "تلاش دوباره" }));
    await waitFor(() => expect(json).toHaveBeenCalledWith("/update/start", { target: "1.1.0", force: true }));
  });

  it("reads the data again from the refresh button", async () => {
    serve(payload());
    const ui = userEvent.setup();
    mount();
    await ui.click(await screen.findByRole("button", { name: "بررسی دوباره" }));
    await waitFor(() => expect(get.mock.calls.filter(([path]) => String(path).startsWith("/api/panel/system/update")).length).toBe(2));
  });
});

describe("channel segment", () => {
  it("draws the saved channel as selected", async () => {
    serve(payload({ channel: "dev", channel_label: "توسعه" }));
    mount();
    const dev = await screen.findByRole("radio", { name: "توسعه" });
    const main = screen.getByRole("radio", { name: "پایدار" });
    expect(dev.getAttribute("aria-checked")).toBe("true");
    expect(main.getAttribute("aria-checked")).toBe("false");
  });

  it("posts the other channel and then draws the one the server saved", async () => {
    serve(payload());
    json.mockResolvedValue({
      ok: true,
      channel: "dev",
      channel_label: "توسعه",
      update_info: { remote_version: "1.0.0", checked: true, update_available: false, label: "" },
      migration_preflight: { blocked: false, tone: "ok", label: "", message: "" },
      can_start_update: false,
      channel_check_message: "",
      channel_check_tone: "ok",
    });
    const ui = userEvent.setup();
    mount();
    await ui.click(await screen.findByRole("radio", { name: "توسعه" }));
    await waitFor(() => expect(json).toHaveBeenCalledWith("/update/channel", { channel: "dev" }));
    await screen.findByText("آخرین نسخه کانال توسعه");
    expect(screen.getByRole("radio", { name: "توسعه" }).getAttribute("aria-checked")).toBe("true");
    expect(screen.queryByRole("button", { name: /^نصب/ })).toBeNull();
  });

  it("keeps the saved channel when the switch is refused", async () => {
    serve(payload());
    json.mockResolvedValue({ ok: false, error: "تغییر کانال ممکن نیست" });
    const ui = userEvent.setup();
    mount();
    await ui.click(await screen.findByRole("radio", { name: "توسعه" }));
    await screen.findByText("تغییر کانال ممکن نیست");
    expect(screen.getByRole("radio", { name: "پایدار" }).getAttribute("aria-checked")).toBe("true");
  });
});

describe("changelog card", () => {
  const SEVEN = payload({
    changelog: {
      title: "تغییرات نسخه‌های جدید",
      has_notes: true,
      total: 7,
      blocks: [
        { version: "1.2.0", items: [item("یک", { topic: "رفع اشکال", tone: "fix", refs: ["#1465", "#1470"] }), item("دو", { topic: "امنیت", tone: "security" }), item("سه", { topic: "پنل" }), item("چهار")] },
        { version: "1.1.0", items: [item("پنج"), item("شش"), item("هفت")] },
      ],
    },
  });

  it("draws a chip by tone, the refs as a trailer and no chip without a topic", async () => {
    serve(SEVEN);
    mount();
    await screen.findByText("یک");
    const chip = (text: string) => screen.getByText(text).closest(".chip");
    expect(chip("رفع اشکال")?.classList.contains("chip--success")).toBe(true);
    expect(chip("امنیت")?.classList.contains("chip--warning")).toBe(true);
    expect(chip("پنل")?.classList.contains("chip--default")).toBe(true);
    expect(screen.getByText("#1465 #1470")).toBeTruthy();
    expect((screen.getByText("چهار").closest("li") as HTMLElement).querySelector(".chip")).toBeNull();
  });

  it("shows the first five changes and reveals the rest from «نمایش همهٔ ۷ تغییر»", async () => {
    serve(SEVEN);
    const ui = userEvent.setup();
    mount();
    await screen.findByText("یک");
    expect(screen.getByText("پنج")).toBeTruthy();
    expect(screen.queryByText("شش")).toBeNull();
    expect(screen.queryByText("هفت")).toBeNull();
    await ui.click(screen.getByRole("button", { name: "نمایش همهٔ ۷ تغییر" }));
    expect(screen.getByText("شش")).toBeTruthy();
    expect(screen.getByText("هفت")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /نمایش همهٔ/ })).toBeNull();
  });

  it("has no show-all button up to five changes", async () => {
    serve(payload({ changelog: { title: "تغییرات", has_notes: true, total: 5, blocks: [{ version: "1.1.0", items: Array.from({ length: 5 }, (_, i) => item(`تغییر ${i}`)) }] } }));
    mount();
    await screen.findByText("تغییر 4");
    expect(screen.queryByRole("button", { name: /نمایش همهٔ/ })).toBeNull();
  });

  it("writes the version heading of each block", async () => {
    serve(SEVEN);
    mount();
    await screen.findByText("یک");
    expect(screen.getAllByRole("heading", { level: 4 }).map((heading) => heading.textContent)).toEqual(["v1.2.0", "v1.1.0"]);
  });

  it("renders note text and topics as text, never as markup", async () => {
    const hostile = '<img src=x onerror="alert(1)"><b>bold</b>';
    serve(payload({ changelog: { title: "تغییرات", has_notes: true, total: 1, blocks: [{ version: "1.1.0", items: [item(hostile, { topic: "<script>x</script>", refs: ["#1<i>"] })] }] } }));
    const { container } = mount();
    expect(await screen.findByText(hostile)).toBeTruthy();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container.querySelector("li i")).toBeNull();
  });

  it("is not drawn without notes", async () => {
    serve(payload({ changelog: { title: "تغییرات نسخهٔ نمونه", has_notes: false, total: 0, blocks: [] } }));
    mount();
    await screen.findByRole("button", { name: "نصب v1.1.0" });
    expect(screen.queryByText("تغییرات نسخهٔ نمونه")).toBeNull();
  });
});
