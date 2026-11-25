"use client";

/** «ریست کاربران تست»: one group of the shop's trial takers gets the trial back, behind a counted confirm. */

import { Button } from "@heroui/react";

import { run } from "../../core/actions";
import { useJson } from "../../core/data";
import { fa } from "../../core/format";
import { GlassSection } from "../../ui/Page";
import { ErrorBlock, LoadingBlock } from "../../ui/States";

export type ResetGroup = { key: string; label: string; hint: string; trials: number; ready: number };

/** «۳ نفر آمادهٔ تست دوباره · از ۸ تست‌گرفته», or that nobody is left. */
export function groupLine(group: Pick<ResetGroup, "ready" | "trials">): string {
  const ready = group.ready > 0 ? `${fa(group.ready)} نفر آمادهٔ تست دوباره` : "کسی برای ریست نیست";
  return `${ready} · از ${fa(group.trials)} تست‌گرفته`;
}

export function TrialResetSection({ onDone }: { onDone: () => void }) {
  const groups = useJson<{ groups: ResetGroup[] }>("/api/panel/trial-users/reset");
  const reset = (group: ResetGroup) =>
    void run(
      `/trial-users/reset/${group.key}`,
      // The server resets at most this many, so someone who became ready after this count is never reset uncounted.
      { confirmed: String(group.ready) },
      {
        ask: {
          title: `${fa(group.ready)} نفر از «${group.label}» دوباره بتوانند تست بگیرند؟`,
          text: "سفارش‌ها و سرویس‌های قبلی‌شان تغییر نمی‌کند؛ کسی که تستش هنوز تمام نشده یا مسدود است ریست نمی‌شود.",
          confirmLabel: "ریست شود",
          tone: "warning",
        },
        refresh: () => {
          groups.reload();
          onDone();
        },
      },
    );
  return (
    <GlassSection title="ریست کاربران تست" description="یک گروه از تست‌گرفته‌های همین فروشگاه، یک بار دیگر تست رایگان بگیرند.">
      {groups.status === "error" && !groups.data ? (
        <ErrorBlock message={groups.message} onRetry={groups.reload} />
      ) : !groups.data ? (
        <LoadingBlock rows={3} />
      ) : (
        <ul className="flex flex-col gap-2">
          {groups.data.groups.map((group) => (
            <li key={group.key} className="inset-tile flex flex-wrap items-center justify-between gap-3 rounded-lg p-3">
              <div className="flex min-w-0 flex-col">
                <span className="text-sm font-medium text-foreground">{group.label}</span>
                <span className="text-xs text-muted">{group.hint}</span>
                <span className="num text-xs text-foreground/80">{groupLine(group)}</span>
              </div>
              <Button variant="outline" className="!h-10 !rounded-lg" isDisabled={group.ready <= 0} onPress={() => reset(group)}>
                ریست
              </Button>
            </li>
          ))}
        </ul>
      )}
    </GlassSection>
  );
}
