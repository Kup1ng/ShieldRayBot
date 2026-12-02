"use client";

import { Button, Tooltip } from "@heroui/react";
import { Segment } from "@heroui-pro/react";

import { Icon } from "@/icons/Icon";

import { Ltr, StatusChip } from "../../ui/Data";
import { GlassSection } from "../../ui/Page";
import { Notice } from "../../ui/States";
import { JobProgress } from "./JobProgress";
import { checkNotice, migrationBanner, versionPair, versionState, type VersionTone } from "./updateLogic";
import type { UpdateActions } from "./useUpdateActions";

const RESTART_PERCENT = 98;

/** The lit box's tint by state, from the status tokens. */
const TONE_BOX: Record<VersionTone, string> = {
  accent: "border-accent/30 bg-accent/10",
  success: "border-success/30 bg-success/10",
  warning: "border-warning/30 bg-warning/10",
  danger: "border-danger/30 bg-danger/10",
};

const TONE_TEXT: Record<VersionTone, string> = { accent: "text-accent", success: "text-success", warning: "text-warning", danger: "text-danger" };

function RefreshButton({ disabled, onPress }: { disabled: boolean; onPress: () => void }) {
  return (
    <Tooltip delay={600}>
      <Button isIconOnly variant="ghost" className="rounded-full" aria-label="بررسی دوباره" isDisabled={disabled} onPress={onPress}>
        <Icon name="solar:refresh-linear" size={20} />
      </Button>
      <Tooltip.Content>
        <p>بررسی دوباره</p>
      </Tooltip.Content>
    </Tooltip>
  );
}

function ChannelPicker({ actions }: { actions: UpdateActions }) {
  const { view, busy, switching } = actions;
  return (
    <div className="flex flex-col gap-2">
      <span id="update-channel-title" className="text-sm font-medium text-foreground">
        کانال آپدیت
      </span>
      <div className="overflow-x-auto">
        <Segment size="sm" aria-labelledby="update-channel-title" selectedKey={view.channel} isDisabled={busy || switching} onSelectionChange={(key) => void actions.switchChannel(String(key))}>
          {view.channels.map((channel) => (
            <Segment.Item key={channel.id} id={channel.id}>
              {channel.label}
            </Segment.Item>
          ))}
        </Segment>
      </div>
      <p className="text-xs text-muted">پایدار برای سرورهای فروش؛ توسعه تغییرات را زودتر می‌گیرد ولی ممکن است ناپایدار باشد.</p>
    </div>
  );
}

function VersionBox({ actions }: { actions: UpdateActions }) {
  const { view, job, busy } = actions;
  const status = job.status;
  const restarting = job.phase === "restarting";
  const failed = job.phase === "error";
  const busyMessage = busy || failed ? (restarting ? job.note : status?.message || "") : null;
  const state = versionState(view, job.phase, busyMessage);
  const pair = versionPair(view, job.phase, status);
  return (
    <div className={`flex flex-col gap-3 rounded-lg border p-4 ${TONE_BOX[state.tone]}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs text-muted">{pair ? "نسخهٔ جدید" : "نسخهٔ نصب‌شده"}</span>
        <StatusChip color={state.tone}>{state.label}</StatusChip>
      </div>
      <div className="flex flex-wrap items-center gap-3 text-3xl leading-tight font-bold" dir="ltr">
        {pair ? (
          <>
            <Ltr className="text-muted">v{pair.from}</Ltr>
            <Icon name="solar:arrow-right-linear" size={24} className="text-muted" />
            <span className="sr-only">به</span>
            <Ltr className={TONE_TEXT[state.tone]}>v{pair.to}</Ltr>
          </>
        ) : (
          <Ltr>v{view.local_version}</Ltr>
        )}
      </div>
      {busy && status ? (
        <JobProgress
          label="پیشرفت آپدیت"
          percent={restarting ? RESTART_PERCENT : Number(status.percent ?? 0)}
          stepLabel={restarting ? "راه‌اندازی مجدد سرویس" : status.step || "در حال اعمال…"}
          message={restarting ? job.note : status.message || ""}
          steps={view.steps}
          currentKey={restarting ? "restart" : status.step_key}
        />
      ) : null}
    </div>
  );
}

/** The panel's installed version, the channel, the state of the update and the one button that installs it. */
export function VersionCard({ actions, reload }: { actions: UpdateActions; reload: () => void }) {
  const { view, job, busy, starting, switching, button } = actions;
  const status = job.status;
  const migration = migrationBanner(view.migration, busy);
  const checkFailure = switching ? null : checkNotice(view, busy);
  return (
    <GlassSection title="نسخهٔ پنل" description="نسخهٔ نصب‌شده را با کانال انتخابی مقایسه کنید." actions={<RefreshButton disabled={busy || switching} onPress={reload} />}>
      {switching ? <Notice tone="warning">در حال بررسی آپدیت این کانال…</Notice> : null}
      {migration ? <Notice tone={migration.tone}>{migration.text}</Notice> : null}
      {checkFailure ? <Notice tone="warning">{checkFailure}</Notice> : null}
      <VersionBox actions={actions} />
      <ChannelPicker actions={actions} />
      {job.phase === "error" && status ? (
        <Notice tone="danger" title="آپدیت ناموفق">
          {status.message || status.error || "خطای ناشناخته — دوباره تلاش کنید."}
        </Notice>
      ) : null}
      {button ? (
        <Button variant="primary" fullWidth className="button--ink !h-12 !rounded-lg px-6 text-sm" isDisabled={button.disabled || starting || switching} isPending={starting} onPress={() => void actions.start()}>
          {button.label}
          {button.version ? (
            <>
              {" "}
              <Ltr>v{button.version}</Ltr>
            </>
          ) : null}
        </Button>
      ) : null}
    </GlassSection>
  );
}
