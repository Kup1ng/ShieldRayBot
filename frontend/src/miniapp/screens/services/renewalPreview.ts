/**
 * The «پس از تمدید» block of a renewal preview, written the Mini App's way: Persian digits, the Persian
 * calendar and days with hours (the server's own lines are written for the bot: «6.97 روز», «2026/12/31»).
 */
import { formatDate, num } from "../../core/format";
import { bytesText } from "./serviceFormat";
import type { RenewPreview } from "./types";

export type PreviewRow = { label: string; value: string; note?: string };

const HOURS_PER_DAY = 24;
const SECONDS_PER_HOUR = 3600;

/** A size, «نامحدود» without a limit and «۰ گیگ» when nothing is left. */
function volumeText(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined) return "نامحدود";
  return bytes > 0 ? bytesText(bytes) : `${num(0)} گیگ`;
}

/** «۶ روز و ۲۳ ساعت», «۳۰ روز», «۵ ساعت»; «نامحدود» without a limit. Rounded to the hour. */
export function durationText(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return "نامحدود";
  if (!(seconds > 0)) return `${num(0)} روز`;
  const hoursTotal = Math.round(seconds / SECONDS_PER_HOUR);
  if (hoursTotal === 0) return `کمتر از ${num(1)} ساعت`;
  const days = Math.floor(hoursTotal / HOURS_PER_DAY);
  const hours = hoursTotal % HOURS_PER_DAY;
  if (!days) return `${num(hours)} ساعت`;
  return hours ? `${num(days)} روز و ${num(hours)} ساعت` : `${num(days)} روز`;
}

/** Whether the remaining volume and the remaining time carry over; an older reply says it once for both. */
function carries(preview: RenewPreview): { volume: boolean; time: boolean } {
  const both = preview.carry_remaining !== false;
  return { volume: preview.carry_volume ?? both, time: preview.carry_time ?? both };
}

const carriedNote = (kept: boolean) => (kept ? "منتقل می‌شود" : "از بین می‌رود");

/**
 * The rows of «پس از تمدید», or null when the server sent only its text lines (then those are shown as
 * they are). The order and the wording follow the server's lines.
 */
export function renewalRows(preview: RenewPreview): PreviewRow[] | null {
  if (preview.remaining_seconds === undefined || !preview.terms) return null;
  const carry = carries(preview);
  const rows: PreviewRow[] = [
    { label: "حجم مانده", value: volumeText(preview.remaining_bytes), note: carriedNote(carry.volume) },
    { label: "حجم پلن", value: volumeText(preview.terms.volume_bytes) },
    { label: "حجم پس از تمدید", value: volumeText(preview.result_remaining_bytes) },
    { label: "زمان مانده", value: durationText(preview.remaining_seconds), note: carriedNote(carry.time) },
    { label: "زمان پلن", value: durationText(preview.terms.duration_seconds || null) },
    {
      label: "زمان پس از تمدید",
      value: durationText(preview.result_seconds),
      note: preview.pending_start ? "پس از اتصال" : undefined,
    },
  ];
  const expire = preview.result_expire ? formatDate(new Date(preview.result_expire * 1000).toISOString()) : "";
  if (expire) rows.push({ label: "انقضای جدید", value: expire });
  return rows;
}

const MIN_LOST_SECONDS = 60;

/**
 * For a plan that does not carry over: what the customer loses and what is left after the renewal, in
 * the Mini App's figures. Null when the plan carries over, nothing is left to lose (an unlimited or
 * used-up quota is not "lost"), or the server sent no figures.
 */
export function carryLossText(preview: RenewPreview): string | null {
  if (preview.remaining_seconds === undefined) return null;
  const carry = carries(preview);
  const lost: string[] = [];
  const bytes = preview.remaining_bytes;
  if (!carry.volume && bytes !== null && bytes !== undefined && bytes > 0) lost.push(`${bytesText(bytes)} حجم`);
  const seconds = preview.remaining_seconds;
  if (!carry.time && seconds !== null && seconds >= MIN_LOST_SECONDS) lost.push(`${durationText(seconds)} زمان`);
  if (!lost.length) return null;
  return (
    `با این تمدید، ${lost.join(" و ")} باقی‌ماندهٔ فعلی شما از بین می‌رود و به دورهٔ جدید منتقل نمی‌شود. ` +
    `بعد از تمدید فقط ${volumeText(preview.result_remaining_bytes)} حجم و ${durationText(preview.result_seconds)} زمانِ همین پلن را خواهید داشت.`
  );
}
