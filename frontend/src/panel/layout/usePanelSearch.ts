"use client";

import { useEffect, useState } from "react";

import { panelGet } from "../core/api";
import { parseHits, type PaletteHit } from "./paletteHits";

export const SEARCH_DEBOUNCE_MS = 250;
/** The server refuses a longer `q` with 422. */
export const SEARCH_QUERY_LIMIT = 60;

export type PanelSearchState = {
  status: "idle" | "loading" | "ready" | "error";
  hits: PaletteHit[];
  retry: () => void;
};

type Settled = { query: string; attempt: number; hits: PaletteHit[]; failed: boolean };

/** The text sent to the server: trimmed and cut to the limit by characters, never mid-pair. */
export function normalizeQuery(raw: string): string {
  return Array.from(raw.trim()).slice(0, SEARCH_QUERY_LIMIT).join("").trimEnd();
}

/**
 * Searches the panel after a pause in typing. Only the newest query counts: a new one aborts the
 * request in flight, and an answer that is not for the current query is never shown.
 */
export function usePanelSearch(input: string, enabled: boolean): PanelSearchState {
  const query = enabled ? normalizeQuery(input) : "";
  const [attempt, setAttempt] = useState(0);
  const [settled, setSettled] = useState<Settled | null>(null);

  useEffect(() => {
    if (!query) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      panelGet<unknown>(`/panel-search?q=${encodeURIComponent(query)}`, { signal: controller.signal })
        .then((payload) => {
          if (!controller.signal.aborted) setSettled({ query, attempt, hits: parseHits(payload), failed: false });
        })
        .catch(() => {
          if (!controller.signal.aborted) setSettled({ query, attempt, hits: [], failed: true });
        });
    }, SEARCH_DEBOUNCE_MS);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [query, attempt]);

  const retry = () => {
    setSettled(null);
    setAttempt((n) => n + 1);
  };
  if (!query) return { status: "idle", hits: [], retry };
  if (!settled || settled.query !== query || settled.attempt !== attempt) return { status: "loading", hits: [], retry };
  return { status: settled.failed ? "error" : "ready", hits: settled.hits, retry };
}
