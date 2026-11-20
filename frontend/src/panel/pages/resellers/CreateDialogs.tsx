"use client";

import { useState, type FormEvent } from "react";

import { run, usePending } from "../../core/actions";
import { useJson } from "../../core/data";
import { FormModal, FormSection, SwitchInput, TextInput } from "../../ui/Fields";
import { Loadable } from "../../ui/States";
import { RiskTagPicker } from "../users/RiskTagChip";
import { FormActions } from "./Actions";
import type { CreateOptions } from "./types";

const OPTIONS_PATH = "/api/panel/resellers/create-options";

/** A Telegram id typed as digits; the server checks the rest. */
export const telegramIdOk = (raw: string): boolean => /^\d{1,15}$/.test(raw.trim());

function CreateForm({ options, onDone, onClose }: { options: CreateOptions; onDone: () => void; onClose: () => void }) {
  const [telegramId, setTelegramId] = useState("");
  const [tag, setTag] = useState("green");
  const [perms, setPerms] = useState<Set<string>>(() => new Set(options.feature_perms.map((perm) => perm.key)));
  const { pending, track } = usePending();

  const togglePerm = (key: string, on: boolean) =>
    setPerms((current) => {
      const next = new Set(current);
      if (on) next.add(key);
      else next.delete(key);
      return next;
    });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void track(async () => {
      const result = await run(
        "/resellers",
        {
          telegram_id: telegramId.trim(),
          color_tag: tag,
          ...Object.fromEntries([...perms].map((key) => [`perm_${key}`, true])),
        },
        { success: "نماینده فعال شد" },
      );
      if (result?.ok) {
        onDone();
        onClose();
      }
    });
  };

  return (
    <form className="flex flex-col gap-4" onSubmit={submit}>
      <p className="text-sm text-muted">بعد از ثبت، اطلاعات ورود به وب‌پنل در تلگرام فرستاده می‌شود.</p>
      <TextInput label="آیدی عددی تلگرام" type="number" value={telegramId} onChange={setTelegramId} required ltr placeholder="123456789" help="مثال: 123456789" />
      <div className="flex flex-col gap-1.5">
        <span className="text-sm font-medium text-foreground">تگ ریسک</span>
        <RiskTagPicker tags={options.color_tags} value={tag} onChange={setTag} />
        <span className="text-xs text-muted">دیفالت «مطمئن» — فقط کارکنان می‌بینند</span>
      </div>
      <FormSection title="سطح دسترسی پنل ربات (وب = بات)" description="هر سوییچ هم‌زمان برای وب‌پنل و ربات اعمال می‌شود.">
        <div className="grid gap-3 sm:grid-cols-2">
          {options.feature_perms.map((perm) => (
            <SwitchInput key={perm.key} label={perm.label} checked={perms.has(perm.key)} onChange={(on) => togglePerm(perm.key, on)} />
          ))}
        </div>
      </FormSection>
      <FormActions submitLabel="ذخیره و ارسال اطلاعات" pending={pending} disabled={!telegramIdOk(telegramId)} onCancel={onClose} />
    </form>
  );
}

function CreateBody({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const options = useJson<CreateOptions>(OPTIONS_PATH);
  return (
    <Loadable state={options} rows={3}>
      {(data) => <CreateForm options={data} onDone={onDone} onClose={onClose} />}
    </Loadable>
  );
}

/** «افزودن نماینده»: the platform owner grants a shop to a bot user. */
export function CreateDialog({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  return (
    <FormModal isOpen={open} onOpenChange={(next) => !next && onClose()} title="افزودن نماینده" description="مدیریت نمایندگی" size="lg">
      {open ? <CreateBody onClose={onClose} onDone={onDone} /> : null}
    </FormModal>
  );
}
