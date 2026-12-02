"use client";

/** A plan-scope setting (`plans` kind): «همهٔ پلن‌ها», or the plans checked from the shop's own list. */

import { CheckGroup, SwitchInput } from "../ui/Fields";
import type { Choice } from "./types";

export const ALL_PLANS = "all";

/** The stored value: `all`, or plan ids joined by commas (empty = no plan). */
export function parseScope(value: string): { all: boolean; ids: string[] } {
  const text = value.trim().toLowerCase();
  if (text === ALL_PLANS) return { all: true, ids: [] };
  return { all: false, ids: text.split(",").map((part) => part.trim()).filter((part) => /^\d+$/.test(part)) };
}

export function serializeScope(all: boolean, ids: string[]): string {
  if (all) return ALL_PLANS;
  return Array.from(new Set(ids)).sort((a, b) => Number(a) - Number(b)).join(",");
}

type Props = { label: string; help?: string; value: string; options: Choice[]; onChange: (value: string) => void };

export function PlanScopeField({ label, help, value, options, onChange }: Props) {
  const scope = parseScope(value);
  const known = new Set(options.map((option) => option.value));
  // A plan the shop no longer sells is dropped from the list it sees and from what it saves.
  const selected = scope.ids.filter((id) => known.has(id));
  return (
    <div className="flex flex-col gap-3">
      <SwitchInput label={`${label}: همهٔ پلن‌ها`} help={help} checked={scope.all} onChange={(all) => onChange(serializeScope(all, selected))} />
      {scope.all ? null : (
        <CheckGroup
          label={label}
          help="فقط پلن‌های انتخاب‌شده؛ اگر هیچ پلنی انتخاب نشود، برای هیچ سرویسی فعال نیست."
          options={options.map((option) => ({ id: option.value, label: option.label }))}
          selected={selected}
          onChange={(ids) => onChange(serializeScope(false, ids))}
          columns
          empty="هنوز پلنی برای فروش ندارید."
        />
      )}
    </div>
  );
}
