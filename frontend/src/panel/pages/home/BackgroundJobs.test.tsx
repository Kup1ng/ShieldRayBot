import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { BackgroundJobs } from "./BackgroundJobs";
import type { JobUsage } from "./types";

afterEach(cleanup);

const EXPIRY: JobUsage = { job_id: "expiry", label: "هشدار کمبود حجم و زمان", runs: 12, average_ms: 4000, max_ms: 9000, failures: 1, overlaps: 2, is_heavy: true };
const BACKUP: JobUsage = { job_id: "scheduled_backup", label: "بکاپ زمان‌بندی‌شده", runs: 1, average_ms: 300, max_ms: 300, failures: 0, overlaps: 0, is_heavy: false };

describe("the background jobs card", () => {
  it("lists the jobs in order, tags the heavy one and counts overlapping runs", () => {
    render(<BackgroundJobs jobs={[EXPIRY, BACKUP]} />);
    const rows = screen.getAllByRole("row").slice(1);
    expect(rows.map((row) => within(row).getAllByRole("rowheader")[0].textContent)).toEqual(["هشدار کمبود حجم و زمانپر مصرف", "بکاپ زمان‌بندی‌شده"]);
    expect(within(rows[0]).getByText("۴٬۰۰۰")).toBeTruthy();
    expect(rows[0].textContent).toContain("هم‌پوشانی");
    expect(rows[1].textContent).not.toContain("هم‌پوشانی");
    expect(within(rows[1]).queryByText("پر مصرف")).toBeNull();
  });

  it("says nothing has run yet before the first job", () => {
    render(<BackgroundJobs jobs={[]} />);
    expect(screen.getByText("هنوز کاری از آخرین راه‌اندازی اجرا نشده.")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });
});
