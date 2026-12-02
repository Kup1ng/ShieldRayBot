"use client";

/** «تحویل پیام‌های تلگرام»: the result of the server's last delivery check, with a button to check right now. */

import { Button } from "@heroui/react";

import { run, usePending } from "../../core/actions";
import { fa, formatDateTime } from "../../core/format";
import { StatusChip } from "../../ui/Data";
import { GlassSection } from "../../ui/Page";
import { Notice } from "../../ui/States";
import type { WebhookHealth } from "./types";

const CHECK_PATH = "/settings/bot/webhook-check";
const MODE_LABEL: Record<WebhookHealth["mode"], string> = { webhook: "Webhook", polling: "Long Polling" };

function Facts({ health }: { health: WebhookHealth }) {
  return (
    <dl className="grid gap-3 sm:grid-cols-3">
      <div className="inset-tile flex flex-col gap-0.5 rounded-lg p-3">
        <dt className="text-xs text-muted">روش دریافت</dt>
        <dd className="text-sm font-semibold">
          <bdi dir="ltr">{MODE_LABEL[health.mode] ?? health.mode}</bdi>
        </dd>
      </div>
      <div className="inset-tile flex flex-col gap-0.5 rounded-lg p-3">
        <dt className="text-xs text-muted">پیام‌های در صف</dt>
        <dd className="text-sm font-semibold">{fa(health.pending_updates)}</dd>
      </div>
      <div className="inset-tile flex flex-col gap-0.5 rounded-lg p-3">
        <dt className="text-xs text-muted">زمان بررسی</dt>
        <dd className="text-sm font-semibold">{formatDateTime(health.checked_at)}</dd>
      </div>
    </dl>
  );
}

export function WebhookHealthCard({ health, checkMinutes, reload }: { health: WebhookHealth | null; checkMinutes: number; reload: () => void }) {
  const { pending, track } = usePending();
  const check = () => track(() => run(CHECK_PATH, {}, { success: "بررسی انجام شد.", refresh: reload }));
  return (
    <GlassSection
      title="تحویل پیام‌های تلگرام"
      description="آخرین نتیجهٔ بررسی اینکه پیام‌های تلگرام به ربات می‌رسند."
      actions={
        <Button size="sm" variant="outline" isPending={pending} onPress={check}>
          بررسی همین حالا
        </Button>
      }
    >
      <div className="flex flex-col gap-4">
        {health ? (
          <>
            <Notice tone={health.ok ? "success" : "danger"} title={health.ok ? "تحویل سالم است" : "مشکل در تحویل"}>
              {health.text}
            </Notice>
            <Facts health={health} />
          </>
        ) : (
          <p className="text-sm text-muted">هنوز بررسی انجام نشده است.</p>
        )}
        <p className="flex items-center gap-2 text-xs text-muted">
          {health ? <StatusChip color={health.ok ? "success" : "danger"}>{health.ok ? "سالم" : "ناموفق"}</StatusChip> : null}
          سرور هر {fa(checkMinutes)} دقیقه این را بررسی می‌کند.
        </p>
      </div>
    </GlassSection>
  );
}
