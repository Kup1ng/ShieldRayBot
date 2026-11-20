"use client";

import { useState, type FormEvent } from "react";

import { run, usePending } from "../../core/actions";
import { useJson } from "../../core/data";
import { FormGrid, FormModal, FormSection, SelectInput, SwitchInput, TextInput } from "../../ui/Fields";
import { Loadable, Notice } from "../../ui/States";
import { RiskTagPicker } from "../users/RiskTagChip";
import { FormActions } from "./Actions";
import type { ChildCreateOptions, CreateOptions, OwnerCreateOptions } from "./types";

const OPTIONS_PATH = "/api/panel/resellers/create-options";

/** A Telegram id typed as digits; the server checks the rest. */
export const telegramIdOk = (raw: string): boolean => /^\d{1,15}$/.test(raw.trim());

function OwnerForm({ options, onDone, onClose }: { options: OwnerCreateOptions; onDone: () => void; onClose: () => void }) {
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

function ChildForm({ options, onDone, onClose }: { options: ChildCreateOptions; onDone: () => void; onClose: () => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [roleId, setRoleId] = useState("");
  const [note, setNote] = useState("");
  const { pending, track } = usePending();
  const noRoles = options.roles.length === 0;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void track(async () => {
      const result = await run("/resellers/create-child", { pg_username: username.trim(), pg_password: password, pg_role_id: roleId, note: note.trim() }, { success: "نماینده ساخته شد" });
      if (result?.ok) {
        onDone();
        onClose();
      }
    });
  };

  return (
    <form className="flex flex-col gap-4" autoComplete="off" onSubmit={submit}>
      <p className="text-sm text-muted">نام کاربری و رمز پنل همان نام کاربری و رمز پاسارگارد است. نقش از پاسارگارد شما انتخاب می‌شود.</p>
      {noRoles ? <Notice tone="warning">نقشی از پاسارگارد شما خوانده نشد؛ بعداً دوباره تلاش کنید.</Notice> : null}
      <FormGrid>
        <TextInput label="نام کاربری پاسارگارد" value={username} onChange={setUsername} required ltr />
        <TextInput label="رمز پاسارگارد" type="password" value={password} onChange={setPassword} required ltr />
      </FormGrid>
      <SelectInput
        label="نقش پاسارگارد"
        value={roleId}
        onChange={setRoleId}
        placeholder="— انتخاب نقش زنده —"
        options={options.roles.map((role) => ({ id: String(role.id), label: role.name }))}
        help="فهرست زنده از پاسارگارد شما — نام نقش، سطح سازمان نیست."
      />
      <TextInput label="یادداشت (اختیاری)" value={note} onChange={setNote} maxLength={200} />
      <FormActions submitLabel="ساخت" pending={pending} disabled={noRoles || !username.trim() || !password || !roleId} onCancel={onClose} />
    </form>
  );
}

function CreateBody({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const options = useJson<CreateOptions>(OPTIONS_PATH);
  return (
    <Loadable state={options} rows={3}>
      {(data) => (data.mode === "owner" ? <OwnerForm options={data} onDone={onDone} onClose={onClose} /> : <ChildForm options={data} onDone={onDone} onClose={onClose} />)}
    </Loadable>
  );
}

/** «افزودن نماینده»: the platform owner grants a shop to a bot user; a representative creates a sub-representative. */
export function CreateDialog({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  return (
    <FormModal isOpen={open} onOpenChange={(next) => !next && onClose()} title="افزودن نماینده" description="مدیریت نمایندگی" size="lg">
      {open ? <CreateBody onClose={onClose} onDone={onDone} /> : null}
    </FormModal>
  );
}
