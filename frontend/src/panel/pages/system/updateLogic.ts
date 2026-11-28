/** Rules of the update tab: the version card's state, the install button, the changelog's visible part, how a channel switch changes the view. */

import type { ChipColor } from "../../core/format";
import type { ChannelReply, Changelog, ChangelogBlock, ChangelogTone, JobStatus, Migration, UpdatePayload } from "./types";
import { isBusy, type JobPhase } from "./useJob";

export type StartButton = { label: string; /** The release the button installs, drawn left-to-right after the label. */ version: string | null; disabled: boolean; retry: boolean };

/** The install button for the job's phase, or null when there is nothing to install. */
export function startButton(phase: JobPhase, data: Pick<UpdatePayload, "can_start" | "migration" | "remote_version">): StartButton | null {
  if (isBusy(phase)) return { label: "در حال اجرا…", version: null, disabled: true, retry: false };
  if (data.migration.blocked) return { label: "آپدیت بلاک شد", version: null, disabled: true, retry: false };
  if (phase === "error") return { label: "تلاش دوباره", version: null, disabled: false, retry: true };
  if (data.can_start) return { label: "نصب", version: data.remote_version, disabled: false, retry: false };
  return null;
}

/** One line for the status chip. */
export function stateLabel(data: UpdatePayload, busyMessage: string | null): string {
  if (busyMessage !== null) return busyMessage || "در حال اجرا…";
  if (data.migration.blocked) return data.migration.label || "مایگریشن ناسازگار";
  if (data.update_available) return `آپدیت کانال ${data.channel_label} آماده است`;
  if (data.checked) return `آخرین نسخه کانال ${data.channel_label}`;
  return data.label;
}

export type VersionTone = "accent" | "success" | "warning" | "danger";
export type VersionState = { tone: VersionTone; label: string };

/** The version card's colour and the state in words: danger after a failed run, accent while an update waits or runs. */
export function versionState(data: UpdatePayload, phase: JobPhase, busyMessage: string | null): VersionState {
  const waiting = data.update_available && !data.migration.blocked;
  const tone: VersionTone = phase === "error" ? "danger" : isBusy(phase) || waiting ? "accent" : data.migration.blocked || !data.checked ? "warning" : "success";
  return { tone, label: stateLabel(data, busyMessage) };
}

/** `vOld → vNew`, only while an update waits, runs or failed; otherwise the card shows just the installed version. */
export function versionPair(data: UpdatePayload, phase: JobPhase, status: JobStatus | null): { from: string; to: string } | null {
  const inJob = isBusy(phase) || phase === "error";
  if (!inJob && !(data.update_available && !data.migration.blocked)) return null;
  const to = (inJob ? status?.to_version : null) || data.remote_version;
  if (!to) return null;
  return { from: (inJob ? status?.from_version : null) || data.local_version, to };
}

/** The notice of a failed version check; every other state is carried by the version card itself. */
export function checkNotice(data: UpdatePayload, busy: boolean): string | null {
  if (busy || data.migration.blocked || data.checked) return null;
  return data.check_message || data.label || null;
}

/** The migration banner, or null when the check found nothing to say. */
export function migrationBanner(migration: Migration, busy: boolean): { tone: "danger" | "warning"; text: string } | null {
  if (busy) return null;
  if (migration.blocked) return { tone: "danger", text: migration.message || migration.label };
  if (migration.tone === "warn" && migration.message) return { tone: "warning", text: migration.message };
  return null;
}

/** The view after `POST /update/channel`: the new channel's check replaces the old one. */
export function applyChannelReply(prev: UpdatePayload, reply: ChannelReply): UpdatePayload {
  const info = reply.update_info ?? {};
  const migration = { ...prev.migration, ...(reply.migration_preflight ?? {}) };
  return {
    ...prev,
    channel: reply.channel ?? prev.channel,
    channel_label: reply.channel_label ?? prev.channel_label,
    channels: reply.channels ?? prev.channels,
    deployed_channel_label: reply.deployed_channel_label ?? prev.deployed_channel_label,
    local_version: reply.local_version ?? prev.local_version,
    remote_version: info.remote_version ?? null,
    checked: Boolean(info.checked),
    update_available: Boolean(info.update_available),
    label: info.label ?? "",
    migration: { blocked: Boolean(migration.blocked), tone: migration.tone ?? "", label: migration.label ?? "", message: migration.message ?? "" },
    can_start: Boolean(reply.can_start_update) && !migration.blocked,
    changelog: reply.changelog ?? prev.changelog,
    check_message: reply.channel_check_message ?? "",
    check_tone: reply.channel_check_tone ?? "",
  };
}

/** Changes shown before «نمایش همهٔ …». */
export const CHANGELOG_LIMIT = 5;

const TONE_COLOR: Record<ChangelogTone, ChipColor> = { fix: "success", security: "warning", topic: "default" };

export function toneColor(tone: ChangelogTone): ChipColor {
  return TONE_COLOR[tone] ?? "default";
}

/** The blocks cut after `limit` changes in total; a block with nothing left is dropped. */
export function limitBlocks(blocks: ChangelogBlock[], limit: number): ChangelogBlock[] {
  let left = limit;
  const out: ChangelogBlock[] = [];
  for (const block of blocks) {
    const items = block.items.slice(0, left);
    if (!items.length) continue;
    out.push({ ...block, items });
    left -= items.length;
  }
  return out;
}

export function hasMoreChanges(changelog: Changelog): boolean {
  return changelog.total > CHANGELOG_LIMIT;
}
