/** The pure parts of a guide's photo steps and videos: which items show, and how the slideshow moves. */

import { num, safeUrl } from "../../core/format";
import type { Guide } from "./types";

/** The only link the server builds for a guide's media (`guide_media_url` in app/api/miniapp_guide_media.py). */
const MEDIA_PATH = /^\/api\/mini\/guide-media\/[0-9a-f]{12}\/(?:p|[1-9][0-9]{0,18})\.[0-9]{10}\.[0-9a-f]{32}$/;

/** A swipe shorter than this is a tap or a scroll, not a change of step. */
export const SWIPE_MIN_PX = 40;

export type GuideStep = { id: string; src: string; caption: string };
export type GuideVideo = { id: string; src: string; title: string };

/** A media link of this origin in exactly the server's shape, as an absolute http(s) URL; "" for anything else. */
export function guideMediaSrc(url: unknown, origin: string = window.location.origin): string {
  const path = String(url || "");
  if (!MEDIA_PATH.test(path)) return "";
  return safeUrl(new URL(path, origin).href);
}

/** The guide's photo steps and videos, keeping only items with a valid link. */
export function guideMedia(guide: Pick<Guide, "media">): { steps: GuideStep[]; videos: GuideVideo[] } {
  const steps: GuideStep[] = [];
  const videos: GuideVideo[] = [];
  for (const item of guide.media ?? []) {
    const src = guideMediaSrc(item?.url);
    if (!src) continue;
    const text = typeof item.caption === "string" ? item.caption : "";
    if (item.kind === "photo") steps.push({ id: String(item.id), src, caption: text });
    else if (item.kind === "video") videos.push({ id: String(item.id), src, title: text });
  }
  return { steps, videos };
}

/**
 * What a guide's row says it holds: «۴ عکس، ۱ ویدیو» for the items this page can show. Media only a bot
 * holds come without a kind, so a guide with nothing to show here says «۳ عکس یا ویدیو»; "" for none.
 */
export function mediaCountText(guide: Pick<Guide, "media" | "media_count">): string {
  const { steps, videos } = guideMedia(guide);
  const parts = [steps.length ? `${num(steps.length)} عکس` : "", videos.length ? `${num(videos.length)} ویدیو` : ""].filter(Boolean);
  if (parts.length) return parts.join("، ");
  const total = Number(guide.media_count) || 0;
  return total > 0 ? `${num(total)} عکس یا ویدیو` : "";
}

export function clampStep(index: number, count: number): number {
  if (count <= 0 || !Number.isFinite(index)) return 0;
  return Math.min(Math.max(0, Math.trunc(index)), count - 1);
}

/**
 * The step a key moves to, or null for a key the slideshow leaves alone. Steps run in reading
 * order, so in a right-to-left page the left arrow moves forward.
 */
export function stepForKey(key: string, index: number, count: number, rtl: boolean): number | null {
  const forward = rtl ? "ArrowLeft" : "ArrowRight";
  const back = rtl ? "ArrowRight" : "ArrowLeft";
  if (key === forward) return clampStep(index + 1, count);
  if (key === back) return clampStep(index - 1, count);
  if (key === "Home") return 0;
  if (key === "End") return clampStep(count - 1, count);
  return null;
}

/**
 * +1 (next), −1 (previous) or 0 for a gesture that moved `dx`, `dy` pixels. The next step lies in
 * reading order, so in a right-to-left page it is pulled in with a swipe to the right.
 */
export function swipeStep(dx: number, dy: number, rtl: boolean): -1 | 0 | 1 {
  if (Math.abs(dx) < SWIPE_MIN_PX || Math.abs(dx) <= Math.abs(dy)) return 0;
  return (rtl ? dx > 0 : dx < 0) ? 1 : -1;
}

/** «مرحلهٔ ۲ از ۵». */
export function stepLabel(index: number, count: number): string {
  return `مرحلهٔ ${num(index + 1)} از ${num(count)}`;
}
