import type { ReactNode } from "react";

import { IconTile, type TileTone } from "./IconTile";

type InfoRowProps = {
  icon: string;
  tone?: TileTone;
  label: ReactNode;
  value?: ReactNode;
  /** Optional control at the row's end (copy button, "افزایش" pill, chevron…). */
  action?: ReactNode;
  /**
   * The label as a small line above the value instead of «label: value», for a row whose value and
   * worded action would not fit one line on a small phone (the balance and its «افزایش» pill).
   */
  stacked?: boolean;
  className?: string;
};

/**
 * Figma "Tag-base": icon tile + «label: value» on a neutral inset row. The value wraps rather
 * than truncating (amounts must be read in full) and sits in its own bidi-isolated span.
 */
export function InfoRow({ icon, tone, label, value, action, stacked = false, className = "" }: InfoRowProps) {
  const hasValue = value !== undefined && value !== null && value !== "";
  return (
    <div className={`inset-tile flex min-h-12 items-center gap-2 rounded-lg p-2 ${className}`}>
      <IconTile icon={icon} tone={tone} />
      {stacked ? (
        <p className="flex min-w-0 flex-1 flex-col">
          <span className="text-xs leading-4 text-muted">{label}</span>
          {hasValue ? <bdi className="text-sm leading-5 font-semibold text-foreground">{value}</bdi> : null}
        </p>
      ) : (
        <p className="min-w-0 flex-1 text-sm leading-5 text-foreground/75">
          <span>{label}</span>
          {hasValue ? (
            <>
              <span aria-hidden>: </span>
              <bdi className="font-semibold text-foreground">{value}</bdi>
            </>
          ) : null}
        </p>
      )}
      {action ? <div className="flex shrink-0 items-center">{action}</div> : null}
    </div>
  );
}
