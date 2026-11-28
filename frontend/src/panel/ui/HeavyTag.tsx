/** The «پر مصرف» tag of a feature whose background work is heavy (DESIGN.md, «Heavy switch»). */

import type { ReactNode } from "react";

import { StatusChip } from "./Data";

export const HEAVY_LABEL = "پر مصرف";

export function HeavyTag() {
  return <StatusChip color="warning">{HEAVY_LABEL}</StatusChip>;
}

/** A title or switch label followed, on the same line, by the tag. */
export function WithHeavyTag({ children }: { children: ReactNode }) {
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      {children}
      <HeavyTag />
    </span>
  );
}
