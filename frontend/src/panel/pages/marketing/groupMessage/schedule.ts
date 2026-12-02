/** «زمان ارسال»: the day and the Tehran time of a scheduled send, as the server's three form fields. */

import { toLatinDigits } from "@/lib/digits";

export type Schedule = { day: string; time: string };

const TIME_PATTERN = /^(\d{1,2}):(\d{2})$/;
const MAX_HOUR = 23;
const MAX_MINUTE = 59;

/** `HH:MM` in English digits from what was typed (any digit script, a single-digit hour), or null when it is not a time of day. */
export function normalizeTime(raw: string): string | null {
  const match = TIME_PATTERN.exec(toLatinDigits(raw).replace(/[:٫]/g, ":").trim());
  if (!match) return null;
  const [hour, minute] = [Number(match[1]), Number(match[2])];
  if (hour > MAX_HOUR || minute > MAX_MINUTE) return null;
  return `${String(hour).padStart(2, "0")}:${match[2]}`;
}

/** `schedule`, `send_day` and `send_time` for a scheduled send; nothing at all for an immediate one. */
export function appendSchedule(form: FormData, schedule: Schedule | null): void {
  if (!schedule) return;
  const time = normalizeTime(schedule.time);
  if (time === null) return;
  form.append("schedule", "1");
  form.append("send_day", schedule.day);
  form.append("send_time", time);
}
