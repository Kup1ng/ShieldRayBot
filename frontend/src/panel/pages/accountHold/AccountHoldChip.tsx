"use client";

import { StatusChip } from "../../ui/Data";
import { holdChip } from "./accountHold";
import type { RowHold } from "./types";

/** «غیرفعال کامل» (or its in-progress state) beside a row's own status; nothing when the row has no hold. */
export function AccountHoldChip({ hold }: { hold: RowHold | null | undefined }) {
  const chip = holdChip(hold?.status);
  return chip ? <StatusChip color={chip.color}>{chip.label}</StatusChip> : null;
}
