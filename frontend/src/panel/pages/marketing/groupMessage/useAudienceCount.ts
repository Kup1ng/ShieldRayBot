"use client";

/** The live «به N نفر می‌رسد» count: asks the page's audience endpoint after a pause in typing. */

import { useCallback, useEffect, useState } from "react";

import { panelGet, PanelError } from "../../../core/api";
import { useDebouncedValue } from "../../finance/chartsFilters";
import { COUNT_DEBOUNCE_MS } from "./audience";
import type { AudienceCountResult, CountState } from "./types";

/** A refused audience (a 400 with a message staff can act on) is not retried; a lost connection is. */
const RULE_STATUS = 400;

type Settled = { query: string; attempt: number; state: CountState };

export function useAudienceCount(pagePath: string, query: string): { state: CountState; retry: () => void } {
  const settledQuery = useDebouncedValue(query, COUNT_DEBOUNCE_MS);
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Settled | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    panelGet<AudienceCountResult>(`${pagePath}/audience?${settledQuery}`, { signal: controller.signal })
      .then((result) => setAnswer({ query: settledQuery, attempt, state: { status: "ready", count: Number(result.count) || 0, label: String(result.label ?? "") } }))
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        const failure = err instanceof PanelError ? err : null;
        setAnswer({ query: settledQuery, attempt, state: { status: "error", message: failure?.message ?? "", retryable: failure?.status !== RULE_STATUS } });
      });
    return () => controller.abort();
  }, [pagePath, settledQuery, attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  // An answer counts only for the query still on screen: after an edit the line shows «counting» until the new one lands.
  const current = answer && answer.query === query && answer.attempt === attempt ? answer.state : null;
  return { state: current ?? { status: "loading" }, retry };
}
