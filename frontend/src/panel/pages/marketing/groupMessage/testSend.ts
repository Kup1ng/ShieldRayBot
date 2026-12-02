/** «ارسال آزمایشی»: the message goes to the sender's own account; the answer is {message} (200) or {error} (400). */

import { currentCsrf, FALLBACK_ERROR, safeMessage } from "../../../core/api";

export type TestSendResult = { ok: boolean; message: string };

const SESSION_ENDED = "نشست شما تمام شده؛ دوباره وارد شوید.";

type TestBody = { message?: unknown; error?: unknown };

async function readBody(res: Response): Promise<TestBody | null> {
  try {
    return (await res.json()) as TestBody | null;
  } catch {
    return null;
  }
}

export async function postTestSend(pagePath: string, form: FormData): Promise<TestSendResult> {
  const token = currentCsrf();
  if (token && !form.has("csrf_token")) form.append("csrf_token", token);
  let res: Response;
  try {
    res = await fetch(`${pagePath}/test`, {
      method: "POST",
      headers: { "X-Panel-Fetch": "1", "X-Requested-With": "fetch", Accept: "application/json", ...(token ? { "X-CSRF-Token": token } : {}) },
      body: form,
      credentials: "same-origin",
      cache: "no-store",
    });
  } catch {
    return { ok: false, message: FALLBACK_ERROR };
  }
  if (res.status === 401) return { ok: false, message: SESSION_ENDED };
  const body = await readBody(res);
  if (res.ok) return { ok: true, message: safeMessage(body?.message, "پیام آزمایشی ارسال شد.") };
  return { ok: false, message: safeMessage(body?.error ?? body?.message) };
}
