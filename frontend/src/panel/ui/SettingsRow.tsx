"use client";

/** A row of a settings list (DESIGN.md, «Settings areas»): icon tile, title, one summary line and a chevron; it opens the detail. */

import type { ReactNode } from "react";

import { IconTile, type TileTone } from "@/components/ui/IconTile";
import { Icon } from "@/icons/Icon";

type RowProps = {
  icon: string;
  tone?: TileTone;
  title: string;
  summary?: ReactNode;
  /** A state chip or similar, drawn at the end of the row before the chevron. */
  trailing?: ReactNode;
};

const ROW_BASE = "inset-tile flex min-h-14 w-full items-center gap-3 rounded-lg px-4 py-3 text-start";
const ROW_CLASS = `${ROW_BASE} outline-none hover:bg-surface-secondary focus-visible:ring-2 focus-visible:ring-focus`;

function RowContent({ icon, tone = "purple", title, summary, trailing, chevron = true }: RowProps & { chevron?: boolean }) {
  return (
    <>
      <IconTile icon={icon} tone={tone} />
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="truncate text-sm font-semibold text-foreground" title={title}>
          {title}
        </span>
        {summary ? (
          <span className="truncate text-xs text-muted" title={typeof summary === "string" ? summary : undefined}>
            {summary}
          </span>
        ) : null}
      </span>
      {trailing ? <span className="shrink-0">{trailing}</span> : null}
      {chevron ? <Icon name="solar:alt-arrow-left-linear" size={20} className="shrink-0 text-muted" /> : null}
    </>
  );
}

export function SettingsRow({ onPress, disabled, ...row }: RowProps & { onPress: () => void; disabled?: boolean }) {
  return (
    <button type="button" onClick={onPress} disabled={disabled} className={`${ROW_CLASS} disabled:cursor-not-allowed disabled:opacity-60`}>
      <RowContent {...row} />
    </button>
  );
}

/** The same row as a link to a page of its own (the marketing list); `href` is a same-site path from the server. */
export function SettingsLinkRow({ href, ...row }: RowProps & { href: string }) {
  return (
    <a href={href} className={ROW_CLASS}>
      <RowContent {...row} />
    </a>
  );
}

/** A row that only reports (no link, no action): no chevron, no hover and no focus stop. */
export function SettingsStaticRow(row: RowProps) {
  return (
    <div className={ROW_BASE}>
      <RowContent {...row} chevron={false} />
    </div>
  );
}
