/**
 * Which receipt photos the Mini App takes: PNG, WEBP, JPG/JPEG and HEIC. The upload step
 * (`prepareReceipt` in screens/account/receipt.tsx) redraws every photo as a bounded JPEG, so a
 * WEBP or HEIC must open on this device; HEIC opens on an iPhone, elsewhere it is refused when picked.
 */

export type ReceiptKind = "png" | "jpeg" | "webp" | "heic";

export const RECEIPT_FORMATS = ["PNG", "WEBP", "JPG", "JPEG", "HEIC"];

const KIND_BY_EXTENSION: Record<string, ReceiptKind> = { png: "png", jpg: "jpeg", jpeg: "jpeg", webp: "webp", heic: "heic" };
const KIND_BY_TYPE: Record<string, ReceiptKind> = {
  "image/png": "png",
  "image/jpeg": "jpeg",
  "image/webp": "webp",
  "image/heic": "heic",
  "image/heif": "heic",
};

/** For the file input: the extensions and the types, so every picker offers only these. */
export const RECEIPT_ACCEPT = [...Object.keys(KIND_BY_EXTENSION).map((ext) => `.${ext}`), ...Object.keys(KIND_BY_TYPE)].join(",");

function extensionOf(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot > 0 ? name.slice(dot + 1).toLowerCase() : "";
}

/** The kind of an accepted receipt photo, or null. A type the browser states must be one of ours too. */
export function receiptKind(file: File): ReceiptKind | null {
  const byType = file.type ? KIND_BY_TYPE[file.type.toLowerCase()] : undefined;
  if (file.type && !byType) return null;
  return byType ?? KIND_BY_EXTENSION[extensionOf(file.name)] ?? null;
}

/** Throws when this device cannot open the photo (a HEIC outside an iPhone); PNG and JPEG always open. */
export async function assertReadable(file: File, kind: ReceiptKind): Promise<void> {
  if (kind === "png" || kind === "jpeg") return;
  const bitmap = await createImageBitmap(file);
  bitmap.close();
}
