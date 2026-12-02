"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { toLatinDigits } from "@/lib/digits";

import { api } from "../../core/api";
import type { ServiceRow, ServicesPayload } from "./types";

export type ServiceList = {
  items: ServiceRow[];
  status: "loading" | "ready" | "error";
  error: string;
  /** The server stopped at its limit; older services are not in the list. */
  truncated: boolean;
  /** The admin placed «اتصال اشتراک قبلی» in the services list (the platform's Mini App only). */
  importEnabled: boolean;
};

const EMPTY: ServiceList = { items: [], status: "loading", error: "", truncated: false, importEnabled: false };
const LIST_PATH = "/api/mini/services?all=1";

/** The name as typed, for a case-insensitive "contains" match (Persian digits read as English ones). */
function needle(text: string): string {
  return toLatinDigits(text).trim().toLowerCase();
}

/**
 * The customer's whole service list, read once when the screen opens: names and cached status only,
 * so it comes in one small reply with no panel read. A search filters it here, at once; a service's own
 * page reads its full details. A reply that arrives after a newer `reset` is dropped.
 */
export function useServiceList(q: string) {
  const [all, setAll] = useState<ServiceList>(EMPTY);
  // Each `reset` bumps the round, which reads the list again.
  const [round, setRound] = useState(0);

  useEffect(() => {
    let current = true;
    api<ServicesPayload>(LIST_PATH).then(
      (data) => {
        if (current) {
          setAll({
            items: data.items ?? [],
            status: "ready",
            error: "",
            truncated: Boolean(data.truncated),
            importEnabled: data.import_enabled === true,
          });
        }
      },
      (err: unknown) => {
        if (current) setAll({ ...EMPTY, status: "error", error: err instanceof Error ? err.message : String(err) });
      },
    );
    return () => {
      current = false;
    };
  }, [round]);

  const list = useMemo<ServiceList>(() => {
    const text = needle(q);
    if (!text) return all;
    return { ...all, items: all.items.filter((service) => String(service.username || "").toLowerCase().includes(text)) };
  }, [all, q]);

  const reset = useCallback(() => {
    setAll(EMPTY);
    setRound((n) => n + 1);
  }, []);

  return { list, reset };
}
