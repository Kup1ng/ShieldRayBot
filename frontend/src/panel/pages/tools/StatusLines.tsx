"use client";

/** Groups of status lines (DESIGN.md, «Status lines»): a state chip, a link or an action per line. */

import type { ReactNode } from "react";

import type { TileTone } from "@/components/ui/IconTile";

import { faText, type ChipColor } from "../../core/format";
import { StatusChip } from "../../ui/Data";
import { GlassSection } from "../../ui/Page";
import { SettingsLinkRow, SettingsRow, SettingsStaticRow } from "../../ui/SettingsRow";
import { EmptyBlock, Notice } from "../../ui/States";
import { sitePath } from "../marketing/MarketingHubPage";
import { PhraseDialog } from "./PhraseDialog";
import type { StatusGroup, StatusLine, StatusTone } from "./types";
import { useStatusActions } from "./useStatusActions";

const CHIP_COLOR: Record<StatusTone, ChipColor> = { ok: "success", warn: "warning", err: "danger", neutral: "default", "": "default" };
const TILE_TONE: Record<StatusTone, TileTone> = { ok: "green", warn: "orange", err: "red", neutral: "gray", "": "purple" };
const DEFAULT_LABEL: Record<StatusTone, string> = { ok: "عادی", warn: "هشدار", err: "خطا", neutral: "بدون داده", "": "" };

// Versions and Latin names stay as the server wrote them, left to right; the digits around them turn Persian.
const LATIN_TOKEN = /(v?\d+(?:\.\d+){2,}|[A-Za-z][A-Za-z0-9._/:-]*)/;

/** A server-built summary with its digits shown in Persian and its identifiers kept Latin. */
export function summaryText(text: string): ReactNode[] {
  return text.split(LATIN_TOKEN).map((part, index) =>
    index % 2 ? (
      <bdi key={index} dir="ltr">
        {part}
      </bdi>
    ) : (
      faText(part)
    ),
  );
}

function StatusLineRow({ line, disabled, onAction }: { line: StatusLine; disabled: boolean; onAction: (line: StatusLine) => void }) {
  // A tone the server adds later still draws as a neutral chip rather than breaking the row.
  const tone: StatusTone = line.tone in CHIP_COLOR ? line.tone : "neutral";
  const row = {
    icon: line.icon,
    tone: TILE_TONE[tone],
    title: line.label,
    summary: line.summary ? <span title={line.summary}>{summaryText(line.summary)}</span> : undefined,
    trailing: tone ? <StatusChip color={CHIP_COLOR[tone]}>{line.tone_label || DEFAULT_LABEL[tone]}</StatusChip> : undefined,
  };
  const href = sitePath(line.href);
  if (href) return <SettingsLinkRow href={href} {...row} />;
  if (sitePath(line.action)) return <SettingsRow onPress={() => onAction(line)} disabled={disabled} {...row} />;
  return <SettingsStaticRow {...row} />;
}

function StatusGroupList({ groups, pendingKey, locked, onAction }: { groups: StatusGroup[]; pendingKey: string | null; locked: boolean; onAction: (line: StatusLine) => void }) {
  return (
    <div className="flex flex-col gap-6">
      {groups.map((group) => (
        <GlassSection key={group.label} title={group.label}>
          <ul className="flex flex-col gap-2">
            {group.items.map((line) => (
              <li key={line.key}>
                <StatusLineRow line={line} disabled={locked || pendingKey === line.key} onAction={onAction} />
              </li>
            ))}
          </ul>
        </GlassSection>
      ))}
    </div>
  );
}

/** The groups of one page with everything its actions need: confirmations, the typed-word dialog and the restart follow-up. */
export function StatusBody({ groups, reload }: { groups: StatusGroup[]; reload: () => void }) {
  const actions = useStatusActions(reload);
  const shown = groups.filter((group) => group.items.length);
  if (!shown.length) return <EmptyBlock icon="solar:server-square-linear" title="موردی برای نمایش نیست" description="دسترسی شما به هیچ بخشی از این صفحه باز نیست." />;
  return (
    <div className="flex flex-col gap-6">
      {actions.waiting ? <Notice tone="warning">{actions.note}</Notice> : null}
      <StatusGroupList groups={shown} pendingKey={actions.pendingKey} locked={actions.waiting} onAction={actions.press} />
      <PhraseDialog line={actions.phraseLine} onClose={actions.closePhrase} onSubmit={actions.submitPhrase} />
    </div>
  );
}
