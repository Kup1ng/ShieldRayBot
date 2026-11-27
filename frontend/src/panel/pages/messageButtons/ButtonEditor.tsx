"use client";

/** The optional buttons under a message: saved sets as chips, one card per button, add / move / delete. */

import { Button, Header, Label, ListBox, Select } from "@heroui/react";

import { OptionCheck, SelectChevron } from "@/components/ui/Glyphs";
import { Icon } from "@/icons/Icon";

import { fa } from "../../core/format";
import { RowMenu, type MenuAction } from "../../ui/Data";
import { SelectInput, TextInput } from "../../ui/Fields";
import { moveItem } from "../marketing/format";
import { LABEL_MAX, newButtonRow, rowsFromPreset, targetLabel, TARGET_LINK, TARGET_PLAN, URL_MAX } from "./buttonRows";
import type { ButtonEditorData, ButtonRow, ButtonTargetGroup } from "./types";

type EditorProps = {
  data: ButtonEditorData;
  rows: ButtonRow[];
  onChange: (rows: ButtonRow[]) => void;
};

/** A select whose choices are grouped under headings (the bot's own grouping of screens). */
function TargetSelect({ label, value, groups, onChange }: { label: string; value: string; groups: ButtonTargetGroup[]; onChange: (value: string) => void }) {
  return (
    <Select className="min-w-0" placeholder="انتخاب کنید" value={value || null} onChange={(key) => key !== null && onChange(String(key))}>
      <Label>{label}</Label>
      <Select.Trigger>
        <Select.Value />
        <SelectChevron />
      </Select.Trigger>
      <Select.Popover>
        <ListBox>
          {groups.map((group, groupIndex) => (
            <ListBox.Section key={`${groupIndex}:${group.label}`}>
              <Header>{group.label}</Header>
              {group.targets.map((target) => (
                <ListBox.Item key={target.value} id={target.value} textValue={target.label}>
                  {target.label}
                  <OptionCheck />
                </ListBox.Item>
              ))}
            </ListBox.Section>
          ))}
        </ListBox>
      </Select.Popover>
    </Select>
  );
}

type RowCardProps = {
  index: number;
  last: boolean;
  row: ButtonRow;
  data: ButtonEditorData;
  onChange: (patch: Partial<ButtonRow>) => void;
  onMove: (step: -1 | 1) => void;
  onRemove: () => void;
};

function rowMenu({ index, last, onMove, onRemove }: Pick<RowCardProps, "index" | "last" | "onMove" | "onRemove">): MenuAction[] {
  const actions: MenuAction[] = [];
  if (index > 0) actions.push({ id: "up", label: "انتقال به بالا", icon: "solar:arrow-up-linear", onAction: () => onMove(-1) });
  if (!last) actions.push({ id: "down", label: "انتقال به پایین", icon: "solar:arrow-down-linear", onAction: () => onMove(1) });
  actions.push({ id: "delete", label: "حذف دکمه", icon: "solar:trash-bin-trash-linear", danger: true, onAction: onRemove });
  return actions;
}

function ButtonRowCard({ index, last, row, data, onChange, onMove, onRemove }: RowCardProps) {
  const number = fa(index + 1);
  const plans = (data.button_plans ?? []).map((plan) => ({ id: String(plan.id), label: plan.name }));
  const styles = data.button_styles.map((style) => ({ id: style.value, label: style.label }));
  return (
    <li className="inset-tile flex flex-col gap-3 rounded-lg p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-medium text-foreground">دکمهٔ {number}</span>
        <RowMenu label={`عملیات دکمهٔ ${number}`} actions={rowMenu({ index, last, onMove, onRemove })} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <TargetSelect label={`مقصد دکمهٔ ${number}`} value={row.target} groups={data.button_target_groups} onChange={(target) => onChange({ target })} />
        <TextInput
          label={`متن دکمهٔ ${number}`}
          value={row.label}
          onChange={(label) => onChange({ label })}
          placeholder={targetLabel(data.button_target_groups, row.target) || "متن دکمه"}
          maxLength={LABEL_MAX}
        />
        {row.target === TARGET_LINK ? (
          <TextInput
            className="sm:col-span-2"
            label={`نشانی لینک دکمهٔ ${number}`}
            value={row.url}
            onChange={(url) => onChange({ url })}
            placeholder="https://"
            help="فقط نشانی https"
            maxLength={URL_MAX}
            ltr
          />
        ) : null}
        {row.target === TARGET_PLAN ? (
          <SelectInput label={`پلن دکمهٔ ${number}`} value={row.plan} options={plans} onChange={(plan) => onChange({ plan })} />
        ) : null}
        <SelectInput label={`رنگ دکمهٔ ${number}`} value={row.style} options={styles} onChange={(style) => onChange({ style })} />
      </div>
    </li>
  );
}

export function ButtonEditor({ data, rows, onChange }: EditorProps) {
  const max = data.button_max;
  const patch = (key: number, change: Partial<ButtonRow>) => onChange(rows.map((row) => (row.key === key ? { ...row, ...change } : row)));
  return (
    <div className="flex flex-col gap-4">
      {data.button_presets.length ? (
        <div role="group" aria-label="قالب‌های ذخیره‌شده" className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-muted">قالب ذخیره‌شده:</span>
          {data.button_presets.map((preset) => (
            <Button key={preset.id} size="sm" variant="outline" onPress={() => onChange(rowsFromPreset(preset, max))}>
              {preset.name}
            </Button>
          ))}
        </div>
      ) : null}
      {rows.length ? (
        <ul aria-label="دکمه‌های پیام" className="flex flex-col gap-3">
          {rows.map((row, index) => (
            <ButtonRowCard
              key={row.key}
              index={index}
              last={index === rows.length - 1}
              row={row}
              data={data}
              onChange={(change) => patch(row.key, change)}
              onMove={(step) => onChange(moveItem(rows, index, step))}
              onRemove={() => onChange(rows.filter((item) => item.key !== row.key))}
            />
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted">بدون دکمه؛ پیام فقط متن دارد.</p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="outline" size="sm" isDisabled={rows.length >= max} onPress={() => onChange([...rows, newButtonRow(data.button_target_groups)])}>
          <Icon name="solar:add-circle-linear" size={18} />
          افزودن دکمه
        </Button>
        <span className="text-xs text-muted">
          <bdi className="num">{fa(rows.length)}</bdi> از <bdi className="num">{fa(max)}</bdi> دکمه
        </span>
      </div>
    </div>
  );
}
