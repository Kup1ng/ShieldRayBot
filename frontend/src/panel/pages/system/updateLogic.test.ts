import { describe, expect, it } from "vitest";

import type { ChangelogBlock, ChangelogItem, UpdatePayload } from "./types";
import { applyChannelReply, checkNotice, hasMoreChanges, limitBlocks, migrationBanner, startButton, stateLabel, toneColor, versionPair, versionState } from "./updateLogic";

const BASE: UpdatePayload = {
  local_version: "1.0.0",
  remote_version: "1.1.0",
  checked: true,
  update_available: true,
  label: "آماده",
  channel: "main",
  channel_label: "پایدار",
  channels: [
    { id: "main", label: "پایدار" },
    { id: "dev", label: "توسعه" },
  ],
  deployed_channel_label: "پایدار",
  migration: { blocked: false, tone: "ok", label: "", message: "" },
  can_start: true,
  changelog: { title: "تغییرات", blocks: [], has_notes: false, total: 0 },
  check_message: "برای کانال پایدار آپدیت جدید هست: 1.0.0 → 1.1.0",
  check_tone: "warn",
  status: { state: "idle" },
  steps: [],
};

const RUNNING = { state: "running", from_version: "1.0.0", to_version: "1.1.0" };
const BLOCKED = { ...BASE, migration: { ...BASE.migration, blocked: true } };

describe("install button", () => {
  it("offers the checked release when there is one to install", () => {
    expect(startButton("idle", BASE)).toEqual({ label: "نصب", version: "1.1.0", disabled: false, retry: false });
  });

  it("is not drawn when there is nothing to install", () => {
    expect(startButton("idle", { ...BASE, can_start: false })).toBeNull();
    expect(startButton("done", { ...BASE, can_start: false })).toBeNull();
  });

  it("is locked while the job runs or restarts", () => {
    expect(startButton("running", BASE)?.disabled).toBe(true);
    expect(startButton("restarting", BASE)?.disabled).toBe(true);
  });

  it("is blocked by an incompatible migration, even after an error", () => {
    expect(startButton("idle", BLOCKED)?.label).toBe("آپدیت بلاک شد");
    expect(startButton("error", BLOCKED)?.disabled).toBe(true);
  });

  it("offers a retry after a failed update even when nothing new is on offer", () => {
    expect(startButton("error", { ...BASE, can_start: false })).toEqual({ label: "تلاش دوباره", version: null, disabled: false, retry: true });
  });
});

describe("version card state", () => {
  it("is accent while an update waits or runs", () => {
    expect(versionState(BASE, "idle", null).tone).toBe("accent");
    expect(versionState({ ...BASE, update_available: false }, "running", "").tone).toBe("accent");
    expect(versionState({ ...BASE, update_available: false }, "restarting", "").tone).toBe("accent");
  });

  it("is success when up to date, with the state in words", () => {
    expect(versionState({ ...BASE, update_available: false }, "idle", null)).toEqual({ tone: "success", label: "آخرین نسخه کانال پایدار" });
  });

  it("is warning when the check failed or the migration check blocks the update", () => {
    expect(versionState({ ...BASE, update_available: false, checked: false, label: "بررسی ناموفق" }, "idle", null)).toEqual({ tone: "warning", label: "بررسی ناموفق" });
    expect(versionState(BLOCKED, "idle", null)).toEqual({ tone: "warning", label: "مایگریشن ناسازگار" });
  });

  it("is danger after a failed run, before every other state", () => {
    expect(versionState(BASE, "error", "پشتیبان‌گیری شکست خورد")).toEqual({ tone: "danger", label: "پشتیبان‌گیری شکست خورد" });
    expect(versionState(BLOCKED, "error", "").tone).toBe("danger");
  });
});

describe("old to new versions", () => {
  it("shows both while an update waits", () => {
    expect(versionPair(BASE, "idle", null)).toEqual({ from: "1.0.0", to: "1.1.0" });
  });

  it("follows the job's own versions while it runs", () => {
    expect(versionPair({ ...BASE, remote_version: "1.2.0" }, "running", RUNNING)).toEqual({ from: "1.0.0", to: "1.1.0" });
    expect(versionPair({ ...BASE, update_available: false }, "restarting", RUNNING)).toEqual({ from: "1.0.0", to: "1.1.0" });
  });

  it("is hidden when up to date, blocked or unchecked", () => {
    expect(versionPair({ ...BASE, update_available: false }, "idle", null)).toBeNull();
    expect(versionPair({ ...BASE, update_available: false }, "done", null)).toBeNull();
    expect(versionPair(BLOCKED, "idle", null)).toBeNull();
    expect(versionPair({ ...BASE, remote_version: null }, "idle", null)).toBeNull();
  });
});

describe("notices and labels", () => {
  it("writes only a failed check as a notice", () => {
    expect(checkNotice({ ...BASE, checked: false, check_message: "بررسی آپدیت ناموفق" }, false)).toBe("بررسی آپدیت ناموفق");
    expect(checkNotice({ ...BASE, checked: false }, true)).toBeNull();
    expect(checkNotice(BASE, false)).toBeNull();
    expect(checkNotice({ ...BLOCKED, checked: false }, false)).toBeNull();
  });

  it("shows the migration problem once, as an error", () => {
    const blocked = { blocked: true, tone: "err", label: "ناسازگار", message: "مایگریشن مقصد ناسازگار است" };
    expect(migrationBanner(blocked, false)).toEqual({ tone: "danger", text: "مایگریشن مقصد ناسازگار است" });
    expect(migrationBanner(blocked, true)).toBeNull();
    expect(migrationBanner({ blocked: false, tone: "warn", label: "", message: "هشدار" }, false)?.tone).toBe("warning");
    expect(migrationBanner(BASE.migration, false)).toBeNull();
  });

  it("words the state", () => {
    expect(stateLabel(BASE, null)).toBe("آپدیت کانال پایدار آماده است");
    expect(stateLabel({ ...BASE, update_available: false }, null)).toBe("آخرین نسخه کانال پایدار");
    expect(stateLabel(BASE, "در حال دریافت")).toBe("در حال دریافت");
    expect(stateLabel(BASE, "")).toBe("در حال اجرا…");
  });
});

const item = (text: string, tone: ChangelogItem["tone"] = "topic"): ChangelogItem => ({ topic: "", text, refs: [], tone });
const block = (version: string, count: number): ChangelogBlock => ({ version, items: Array.from({ length: count }, (_, i) => item(`${version}-${i}`)) });

describe("changelog", () => {
  it("colours a topic by its tone", () => {
    expect(toneColor("fix")).toBe("success");
    expect(toneColor("security")).toBe("warning");
    expect(toneColor("topic")).toBe("default");
  });

  it("cuts the visible changes across blocks and drops a block with nothing left", () => {
    const cut = limitBlocks([block("1.2.0", 3), block("1.1.0", 4), block("1.0.0", 2)], 5);
    expect(cut.map((b) => [b.version, b.items.length])).toEqual([
      ["1.2.0", 3],
      ["1.1.0", 2],
    ]);
  });

  it("keeps everything under the limit", () => {
    expect(limitBlocks([block("1.1.0", 2)], 5)[0].items).toHaveLength(2);
  });

  it("offers «show all» only past five changes", () => {
    const base = BASE.changelog;
    expect(hasMoreChanges({ ...base, total: 5 })).toBe(false);
    expect(hasMoreChanges({ ...base, total: 6 })).toBe(true);
  });
});

describe("channel switch", () => {
  it("replaces the check with the new channel's", () => {
    const next = applyChannelReply(BASE, {
      ok: true,
      channel: "dev",
      channel_label: "توسعه",
      update_info: { remote_version: "1.0.0", checked: true, update_available: false, label: "" },
      migration_preflight: { blocked: true, label: "x", message: "y", tone: "err" },
      can_start_update: true,
      channel_check_message: "آپدیت جدیدی نیست",
      channel_check_tone: "ok",
    });
    expect(next.channel).toBe("dev");
    expect(next.update_available).toBe(false);
    expect(next.can_start).toBe(false);
    expect(next.migration.blocked).toBe(true);
    expect(next.check_tone).toBe("ok");
    expect(next.local_version).toBe("1.0.0");
  });
});
