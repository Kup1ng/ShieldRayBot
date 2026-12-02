/** A payment's receipt photos: the address of one photo, the step between photos and the menu label. */

import { fa } from "../../core/format";

/** Several photos of one receipt are numbered from 0; one photo keeps the plain address. */
export function receiptPhotoUrl(paymentId: number, index: number, count: number): string {
  return count > 1 ? `/payments/${paymentId}/receipt?n=${index}` : `/payments/${paymentId}/receipt`;
}

/** The photo after stepping `delta` places; it stops at the first and last photo. */
export function stepReceipt(index: number, delta: number, count: number): number {
  return Math.min(Math.max(index + delta, 0), Math.max(count - 1, 0));
}

export function receiptMenuLabel(count: number): string {
  return count > 1 ? `مشاهده رسید (${fa(count)})` : "مشاهده رسید";
}
