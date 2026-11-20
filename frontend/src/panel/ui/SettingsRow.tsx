"use client";

/** A row of a settings list (DESIGN_SYSTEM §6-2): icon tile, title, one summary line and a chevron; it opens the detail. */

import type { ReactNode } from "react";

import { IconTile, type TileTone } from "@/components/ui/IconTile";
import { Icon } from "@/icons/Icon";

export function SettingsRow({ icon, tone = "purple", title, summary, onPress }: { icon: string; tone?: TileTone; title: string; summary?: ReactNode; onPress: () => void }) {
  return (
    <button
      type="button"
      onClick={onPress}
      className="inset-tile flex min-h-14 w-full items-center gap-3 rounded-lg px-4 py-3 text-start outline-none hover:bg-surface-secondary focus-visible:ring-2 focus-visible:ring-focus"
    >
      <IconTile icon={icon} tone={tone} />
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="text-sm font-semibold text-foreground">{title}</span>
        {summary ? <span className="truncate text-xs text-muted">{summary}</span> : null}
      </span>
      <Icon name="solar:alt-arrow-left-linear" size={20} className="shrink-0 text-muted" />
    </button>
  );
}
