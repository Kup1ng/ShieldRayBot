"use client";

/** A «threshold» setting: a number and the unit it is measured in (percent, gigabytes or days). */

import { SelectInput, TextInput } from "../ui/Fields";
import type { Choice } from "./types";

/** The range of each unit, as the server clamps it (app/services/alert_thresholds.py). */
export const UNIT_LIMITS: Record<string, [number, number]> = { pct: [1, 99], gb: [1, 100000], day: [1, 3650] };

export function unitLimits(unit: string): [number, number] {
  return UNIT_LIMITS[unit] ?? UNIT_LIMITS.pct;
}

type Props = {
  label: string;
  help?: string;
  value: string;
  unit: string;
  units: Choice[];
  onValue: (value: string) => void;
  onUnit: (unit: string) => void;
};

export function ThresholdField({ label, help, value, unit, units, onValue, onUnit }: Props) {
  const [min, max] = unitLimits(unit);
  // The help explains both controls, so it sits under the row instead of squeezing the number.
  return (
    <div className="flex flex-col gap-1.5">
      <div className="grid grid-cols-[minmax(0,1fr)_8rem] items-end gap-3">
        <TextInput label={label} type="number" value={value} onChange={onValue} min={min} max={max} step={1} />
        <SelectInput label="واحد" value={unit} onChange={onUnit} options={units.map((choice) => ({ id: choice.value, label: choice.label }))} />
      </div>
      {help ? <p className="text-xs text-muted">{help}</p> : null}
    </div>
  );
}
