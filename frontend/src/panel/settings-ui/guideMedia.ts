/** Rules of the guide media editor: the two lists, the limits, and what may reach an `src`. */

import { fa } from "../core/format";
import type { GuideMediaItem } from "./types";

/** One Telegram album; the same cap as MAX_MEDIA_PER_GUIDE on the server. */
export const MAX_MEDIA = 10;
/** The same cap as MEDIA_CAPTION_MAX on the server. */
export const CAPTION_MAX = 200;
const MB = 1024 * 1024;
export const PHOTO_MAX_BYTES = 10 * MB;
export const VIDEO_MAX_BYTES = 50 * MB;
export const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"];
export const VIDEO_TYPES = ["video/mp4"];

export type MediaKind = "photo" | "video";

/** The file route the server builds for a preview (`guide_media_file` in app/api/guide_media_pages.py). */
const PREVIEW_PATH = /^\/(?:shop-)?settings\/guides\/media\/file\/[0-9a-f]{32}\.(?:jpg|png|webp|mp4)$/;

/** A preview link in exactly the server's shape, else "" (nothing else may reach an `src` or `href`). */
export function safePreview(preview: unknown): string {
  const path = String(preview || "");
  return PREVIEW_PATH.test(path) ? path : "";
}

/** The steps (photos) and the videos, each in the album's order. */
export function splitMedia(items: GuideMediaItem[]): Record<MediaKind, GuideMediaItem[]> {
  return { photo: items.filter((item) => item.kind !== "video"), video: items.filter((item) => item.kind === "video") };
}

/** «مرحلهٔ ۲» or «ویدیوی ۱». */
export function mediaLabel(kind: MediaKind, index: number): string {
  return kind === "video" ? `ویدیوی ${fa(index + 1)}` : `مرحلهٔ ${fa(index + 1)}`;
}

/** Why a picked file cannot be uploaded to this list, or "" when it can. */
export function uploadProblem(file: Pick<File, "type" | "size">, kind: MediaKind): string {
  const photo = kind === "photo";
  if (!(photo ? PHOTO_TYPES : VIDEO_TYPES).includes(file.type)) {
    return photo ? "برای مراحل فقط عکس JPG، PNG یا WebP بفرستید." : "فقط ویدیوی MP4 پذیرفته می‌شود.";
  }
  const limit = photo ? PHOTO_MAX_BYTES : VIDEO_MAX_BYTES;
  if (file.size <= 0 || file.size > limit) return `حجم فایل باید کمتر از ${fa(limit / MB)} مگابایت باشد.`;
  return "";
}

/** The caption as the server will keep it (one line), its length in characters as the server counts them, and whether it is too long. */
export function tidyCaption(text: string): { value: string; length: number; tooLong: boolean } {
  const value = text.replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim();
  const length = Array.from(value).length;
  return { value, length, tooLong: length > CAPTION_MAX };
}

/** «۴ از ۱۰ فایل». */
export function usageText(count: number): string {
  return `${fa(count)} از ${fa(MAX_MEDIA)} فایل`;
}
