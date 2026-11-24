"use client";

import { useEffect } from "react";

/**
 * The steps of a flow (buy, renew, top-up, payment) replace each other on one screen. Each step opens at
 * the top of the page, as a new screen does (`go` scrolls the same way), rather than where the previous
 * step's button was pressed, so its title and first field are in view.
 */
export function useStepScroll(step: string): void {
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [step]);
}
