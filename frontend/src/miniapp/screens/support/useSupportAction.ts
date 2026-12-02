"use client";

import { useCallback } from "react";

import { openTelegramLink } from "../../core/telegram";
import { useMini } from "../../state/store";

/**
 * What pressing «پشتیبانی» does: in link mode open the shop's support chat (Telegram's own
 * viewer for t.me links), otherwise open the ticket screen. A link that cannot be opened
 * never leaves the person on a dead button: they get the ticket screen instead.
 */
export function useSupportAction(): () => void {
  const { customer, go } = useMini();
  const url = customer?.support_mode === "link" ? String(customer.support_url || "") : "";
  return useCallback(() => {
    if (url && openTelegramLink(url)) return;
    go("support");
  }, [go, url]);
}
