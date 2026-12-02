"use client";

/** «قالب‌های دکمه»: save the buttons being edited under a name, or delete a saved set. */

import { useState, type FormEvent } from "react";

import { run } from "../../core/actions";
import { fa } from "../../core/format";
import { RowMenu } from "../../ui/Data";
import { FormModal, SubmitButton, TextInput } from "../../ui/Fields";
import { appendButtonFields, PRESET_NAME_MAX } from "./buttonRows";
import type { ButtonEditorData, ButtonPreset, ButtonRow } from "./types";

export const PRESETS_PATH = "/message-buttons/presets";

type ModalProps = {
  open: boolean;
  onClose: () => void;
  data: Pick<ButtonEditorData, "button_presets" | "button_preset_limit">;
  rows: ButtonRow[];
  /** Reload the page data so the chips and the list show the change. */
  reload: () => void;
};

/** The post that saves (or replaces, by name) one set. */
export function presetForm(name: string, rows: readonly ButtonRow[]): FormData {
  const form = new FormData();
  form.append("name", name.trim());
  appendButtonFields(form, rows);
  return form;
}

/** Whether saving under `name` would need a free slot: a name already saved replaces its set. */
export function needsFreeSlot(presets: readonly ButtonPreset[], name: string): boolean {
  const wanted = name.trim();
  return !presets.some((preset) => preset.name === wanted);
}

function PresetRow({ preset, reload }: { preset: ButtonPreset; reload: () => void }) {
  const remove = () =>
    void run(`${PRESETS_PATH}/${preset.id}/delete`, {}, {
      ask: { title: "حذف قالب دکمه", text: `قالب «${preset.name}» حذف شود؟ پیام‌هایی که قبلاً ارسال شده‌اند تغییر نمی‌کنند.`, confirmLabel: "حذف", tone: "danger" },
      success: "قالب حذف شد.",
      refresh: reload,
    });
  return (
    <li className="inset-tile flex items-center justify-between gap-3 rounded-lg p-3">
      <div className="flex min-w-0 flex-col gap-0.5">
        <span className="truncate text-sm font-medium text-foreground" title={preset.name}>
          {preset.name}
        </span>
        <span className="text-xs text-muted">{fa(preset.buttons.length)} دکمه</span>
      </div>
      <RowMenu label={`عملیات قالب ${preset.name}`} actions={[{ id: "delete", label: "حذف قالب", icon: "solar:trash-bin-trash-linear", danger: true, onAction: remove }]} />
    </li>
  );
}

export function ButtonPresetsModal({ open, onClose, data, rows, reload }: ModalProps) {
  const [name, setName] = useState("");
  const [pending, setPending] = useState(false);
  const presets = data.button_presets;
  const full = presets.length >= data.button_preset_limit && needsFreeSlot(presets, name);
  const canSave = name.trim().length > 0 && rows.length > 0 && !full;

  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (pending || !canSave) return;
    setPending(true);
    try {
      const result = await run(PRESETS_PATH, presetForm(name, rows), { success: "قالب دکمه ذخیره شد.", refresh: reload });
      if (result?.ok) setName("");
    } finally {
      setPending(false);
    }
  };

  return (
    <FormModal isOpen={open} onOpenChange={(next) => !next && onClose()} title="قالب‌های دکمه" description="دکمه‌های فعلی را با یک نام ذخیره کنید تا در پیام بعدی با یک لمس بیایند." size="md">
      <form className="flex flex-col gap-3" onSubmit={(event) => void save(event)} aria-label="ذخیرهٔ قالب دکمه">
        <TextInput
          label="نام قالب"
          value={name}
          onChange={setName}
          maxLength={PRESET_NAME_MAX}
          placeholder="مثلاً تمدید و پشتیبانی"
          help={
            rows.length
              ? `${fa(rows.length)} دکمهٔ فعلی ذخیره می‌شود؛ نام تکراری قالب قبلی را جایگزین می‌کند.`
              : "ابتدا دست‌کم یک دکمه به پیام اضافه کنید."
          }
        />
        {full ? <p className="text-xs text-danger">به سقف {fa(data.button_preset_limit)} قالب رسیده‌اید؛ یک قالب را حذف کنید یا نام یکی از قالب‌ها را بنویسید تا جایگزین شود.</p> : null}
        <div>
          <SubmitButton pending={pending} isDisabled={!canSave}>
            ذخیرهٔ قالب
          </SubmitButton>
        </div>
      </form>
      <section aria-label="قالب‌های ذخیره‌شده" className="flex flex-col gap-3">
        <h4 className="text-sm font-semibold text-foreground">
          قالب‌های ذخیره‌شده <span className="text-xs font-normal text-muted">({fa(presets.length)} از {fa(data.button_preset_limit)})</span>
        </h4>
        {presets.length ? (
          <ul className="flex flex-col gap-2">
            {presets.map((preset) => (
              <PresetRow key={preset.id} preset={preset} reload={reload} />
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted">هنوز قالبی ذخیره نشده است.</p>
        )}
      </section>
    </FormModal>
  );
}
