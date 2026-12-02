/**
 * After the first-run wizard (or a restart from the settings) the panel is sent to /login?restarting=1
 * while the service comes back. The page waits for the public health check, then drops the hint.
 */

export const RESTARTING_TEXT = "در حال ری‌استارت سرویس…";
export const RESTART_SLOW_TEXT = "ری‌استارت طول کشید — در صورت نیاز: sudo systemctl restart pgclockbot";
export const RESTART_PARAM = "restarting";

const POLL_MS = 800;
const MAX_TRIES = 45;
/** A service that answers right away is the old process still shutting down, so a first answer needs this long to count. */
const SETTLE_MS = 4000;

export type RestartOutcome = "back" | "slow" | "stopped";

type WatchOptions = {
  signal: AbortSignal;
  /** True when the health check answered with success. */
  probe?: () => Promise<boolean>;
  sleep?: (ms: number) => Promise<void>;
  now?: () => number;
};

async function healthAnswers(): Promise<boolean> {
  try {
    return (await fetch("/health", { cache: "no-store" })).ok;
  } catch {
    return false;
  }
}

const wait = (ms: number) => new Promise<void>((resolve) => window.setTimeout(resolve, ms));

/** Resolves "back" once the service answers again, "slow" after about a minute, "stopped" when aborted. */
export async function waitForService({ signal, probe = healthAnswers, sleep = wait, now = Date.now }: WatchOptions): Promise<RestartOutcome> {
  const startedAt = now();
  let sawDown = false;
  for (let attempt = 0; attempt < MAX_TRIES; attempt += 1) {
    await sleep(POLL_MS);
    if (signal.aborted) return "stopped";
    if (await probe()) {
      if (sawDown || now() - startedAt > SETTLE_MS) return "back";
    } else {
      sawDown = true;
    }
  }
  return signal.aborted ? "stopped" : "slow";
}

/** The address without the restart flag, so a reload does not bring the hint back. */
export function withoutRestartFlag(search: string): string {
  const params = new URLSearchParams(search);
  params.delete(RESTART_PARAM);
  const rest = params.toString();
  return rest ? `?${rest}` : "";
}
