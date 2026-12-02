"use client";

import { useEffect } from "react";

export const BUSY_POLL_MS = 5000;

/**
 * While a background tool runs, re-read the page every few seconds so its state follows along.
 * Nothing is read while the tab is hidden; coming back reads once straight away.
 */
export function useBusyRefresh(busy: boolean, reload: () => void): void {
  useEffect(() => {
    if (!busy) return;
    const tick = () => {
      if (!document.hidden) reload();
    };
    const timer = window.setInterval(tick, BUSY_POLL_MS);
    document.addEventListener("visibilitychange", tick);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [busy, reload]);
}
