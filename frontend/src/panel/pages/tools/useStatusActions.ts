"use client";

import { toast } from "@heroui/react";
import { useCallback, useState } from "react";

import { run, type Ask } from "../../core/actions";
import { useServiceRestart } from "../system/useServiceRestart";
import type { StatusLine } from "./types";

/** The line whose action stops the server for a few seconds and must be followed until it is back. */
export const RESTART_KEY = "restart";

function askOf(line: StatusLine): Ask {
  return { title: line.confirm_title, text: line.confirm, confirmLabel: line.confirm_label, tone: "warning" };
}

/** Posting the actions of status lines: confirmation, one post at a time, reload afterwards, restart follow-up. */
export function useStatusActions(reload: () => void) {
  const [pendingKey, setPendingKey] = useState<string | null>(null);
  const [phraseLine, setPhraseLine] = useState<StatusLine | null>(null);
  const restart = useServiceRestart(() => {
    toast.success("سرویس دوباره بالا آمد.");
    reload();
  });
  const { baseline, begin } = restart;

  const post = useCallback(
    async (line: StatusLine, fields: Record<string, string>, ask?: Ask): Promise<boolean> => {
      setPendingKey(line.key);
      try {
        if (line.key === RESTART_KEY) {
          const boot = await baseline();
          const result = await run(line.action, fields, { ask });
          if (result?.ok) begin(boot);
          return Boolean(result?.ok);
        }
        const result = await run(line.action, fields, { ask, refresh: reload });
        return Boolean(result?.ok);
      } finally {
        setPendingKey(null);
      }
    },
    [baseline, begin, reload],
  );

  const press = useCallback(
    (line: StatusLine) => {
      if (line.confirm_phrase) setPhraseLine(line);
      else void post(line, {}, askOf(line));
    },
    [post],
  );

  const submitPhrase = useCallback(
    async (line: StatusLine, typed: string) => {
      // A refused phrase keeps the dialog open so the owner can correct it.
      if (await post(line, { confirm_phrase: typed })) setPhraseLine(null);
    },
    [post],
  );

  return { press, pendingKey, phraseLine, closePhrase: () => setPhraseLine(null), submitPhrase, waiting: restart.waiting, note: restart.note };
}
