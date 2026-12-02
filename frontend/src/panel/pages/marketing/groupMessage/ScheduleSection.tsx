"use client";

/** «زمان ارسال»: a switch that reveals the day and the Tehran time of a scheduled send. */

import { FormGrid, SelectInput, SwitchInput, TextInput } from "../../../ui/Fields";
import { GlassSection } from "../../../ui/Page";
import { normalizeTime } from "./schedule";
import type { SendDay } from "./types";

export type ScheduleDraft = { enabled: boolean; day: string; time: string };

export function initialSchedule(days: readonly SendDay[]): ScheduleDraft {
  return { enabled: false, day: String(days[0]?.offset ?? 0), time: "" };
}

/** A scheduled send needs a valid time; an immediate one needs nothing. */
export function isScheduleReady(draft: ScheduleDraft): boolean {
  return !draft.enabled || normalizeTime(draft.time) !== null;
}

type Props = { draft: ScheduleDraft; days: readonly SendDay[]; onChange: (draft: ScheduleDraft) => void };

export function ScheduleSection({ draft, days, onChange }: Props) {
  return (
    <GlassSection title="زمان ارسال">
      <SwitchInput
        label="ارسال در زمان مشخص"
        help="خاموش: پیام همین حالا در صف ارسال قرار می‌گیرد."
        checked={draft.enabled}
        onChange={(enabled) => onChange({ ...draft, enabled })}
      />
      {draft.enabled ? (
        <FormGrid>
          <SelectInput
            label="روز"
            value={draft.day}
            onChange={(day) => onChange({ ...draft, day })}
            options={days.map((day) => ({ id: String(day.offset), label: day.label }))}
          />
          <TextInput label="ساعت" ltr value={draft.time} onChange={(time) => onChange({ ...draft, time })} placeholder="09:30" maxLength={5} help="به وقت تهران، مثل ۰۹:۳۰" />
        </FormGrid>
      ) : null}
    </GlassSection>
  );
}
