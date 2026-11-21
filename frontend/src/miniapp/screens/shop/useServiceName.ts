"use client";

import { useState } from "react";

import { ApiError } from "../../core/api";
import type { CustomerSummary } from "../../types";
import { cleanServiceName, serviceNameProblem } from "./serviceName";

/** `X-Mini-Error` of a purchase the server refused because of the service name (a rule, or a name in use). */
const NAME_ERROR_CODE = "service_name";

/**
 * The service name of a purchase: what the customer typed, whether the field may still change, and
 * the value to send. Every buyer may name the service; where the shop requires a name it cannot be
 * left blank. `check()` is called when the customer tries to pay; `reject(err)` keeps the server's
 * reason under the field until the name changes.
 */
export function useServiceName(options: CustomerSummary["checkout"], notify: (text: string, tone: "err") => void) {
  const required = Boolean(options?.service_name_required);
  const [value, setValue] = useState("");
  const [tried, setTried] = useState(false);
  const [serverProblem, setServerProblem] = useState("");
  // Once an order carries its name (a payment started, or its start may have gone through) it must not change.
  const [pinned, setPinned] = useState(false);

  /** True when the name may be sent; otherwise says why not and returns false. */
  const check = (): boolean => {
    if (!required && !value.trim()) return true;
    const problem = serviceNameProblem(value);
    if (!problem) return true;
    setTried(true);
    notify(problem, "err");
    return false;
  };

  return {
    required,
    value,
    setValue: (next: string) => {
      setValue(next);
      setServerProblem("");
    },
    tried,
    serverProblem,
    pinned,
    pin: () => setPinned(true),
    unpin: () => setPinned(false),
    check,
    /** A refused purchase: when the name was the reason (e.g. already in use), the field shows it. */
    reject: (err: unknown) => {
      if (err instanceof ApiError && err.code === NAME_ERROR_CODE) setServerProblem(err.message);
    },
    /** The body field to add to a purchase request: the typed name, or nothing for the shop's own pattern. */
    field: (): { service_name?: string } => (required || value.trim() ? { service_name: cleanServiceName(value) } : {}),
    /** A purchase finished: the next one starts with an empty field. */
    clear: () => {
      setValue("");
      setTried(false);
      setServerProblem("");
      setPinned(false);
    },
  };
}
