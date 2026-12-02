import { toast } from "@heroui/react";

import { FALLBACK_ERROR, PanelError, panelSend } from "../../core/api";

export type JsonResult<T> = { ok: true; data: T } | { ok: false; status: number; message: string };

/**
 * One JSON request of the discount screens. A refusal comes back as its Persian `detail`
 * (the server's own sentence), never thrown; a lost session has already moved to the login page.
 */
export async function sendJson<T>(method: "POST" | "PUT" | "DELETE", path: string, body?: unknown): Promise<JsonResult<T>> {
  try {
    return { ok: true, data: await panelSend<T>(method, path, body) };
  } catch (err) {
    if (err instanceof PanelError) return { ok: false, status: err.status, message: err.message };
    return { ok: false, status: 0, message: FALLBACK_ERROR };
  }
}

/** Show a failed request to the staff member. */
export function toastFailure(result: { message: string }): void {
  toast.danger(result.message || FALLBACK_ERROR);
}
