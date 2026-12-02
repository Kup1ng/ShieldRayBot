"use client";

import { useState, type FormEvent } from "react";

import { run, usePending } from "../../core/actions";
import type { ActionResult } from "../../core/api";
import { Ltr } from "../../ui/Data";
import { SHOP_SWITCH_LOCKED } from "../accountHold/accountHold";
import { FormSection, SwitchInput, TextInput } from "../../ui/Fields";
import { GlassSection } from "../../ui/Page";
import { FormActions } from "./Actions";
import { buildEditFields, type EditFormState } from "./editFields";
import { parseIdList } from "./idList";
import { IdListInput } from "./IdListInput";
import type { ResellerEdit } from "./types";

function initialState(data: ResellerEdit): EditFormState {
  const { profile } = data;
  return {
    perms: [...data.selected_perms],
    webPassword: "",
    botAdminIds: parseIdList(profile.bot_admin_ids),
    isActive: profile.is_active,
  };
}

function Identities({ data }: { data: ResellerEdit }) {
  const { web_username: web, bot_username: bot } = data.profile;
  return (
    <p className="text-sm text-muted">
      وب: {web ? <Ltr>{web}</Ltr> : "هنوز ساخته نشده"} · ربات: {bot ? <Ltr>@{bot}</Ltr> : "—"}
    </p>
  );
}

/** The main edit form: permissions, web password, bot admins and the active switch. */
export function EditProfileForm({ data, onSettled }: { data: ResellerEdit; onSettled: (result: ActionResult | null) => void }) {
  const [form, setForm] = useState<EditFormState>(() => initialState(data));
  const { pending, track } = usePending();
  const { profile } = data;
  // An open account hold keeps the shop off; only its release from the list turns it on again.
  const held = Boolean(data.account_hold?.hold);
  const set = <K extends keyof EditFormState>(key: K, value: EditFormState[K]) => setForm((current) => ({ ...current, [key]: value }));

  const togglePerm = (key: string, on: boolean) => set("perms", on ? Array.from(new Set([...form.perms, key])) : form.perms.filter((k) => k !== key));

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void track(async () => onSettled(await run(`/resellers/${data.user.id}/edit`, buildEditFields(form))));
  };

  return (
    <GlassSection title="مشخصات و دسترسی‌ها" description="دسترسی‌ها، رمز وب‌پنل و ادمین‌های ربات این نماینده">
      <form className="flex flex-col gap-5" autoComplete="off" onSubmit={submit}>
        <FormSection title="سطح دسترسی (وب = بات)" description="هر مورد برای هر دو محیط یکسان اعمال می‌شود؛ نماینده از ربات بیشتر از وب نمی‌تواند.">
          <div className="grid gap-3 sm:grid-cols-2">
            {data.feature_perms.map((perm) => (
              <SwitchInput key={perm.key} label={perm.label} checked={form.perms.includes(perm.key)} onChange={(on) => togglePerm(perm.key, on)} />
            ))}
          </div>
          {data.miniapp_status ? (
            <p role="status" className="text-xs text-muted">
              وضعیت مینی‌اپ فروشگاه: {data.miniapp_status}
            </p>
          ) : null}
        </FormSection>

        <Identities data={data} />

        {profile.web_username ? (
          <TextInput
            label="رمز عبور وب‌پنل"
            type="password"
            value={form.webPassword}
            onChange={(value) => set("webPassword", value)}
            ltr
            placeholder="خالی = حفظ رمز فعلی"
            help="اختیاری — با وارد کردن رمز جدید، رمز وب‌پنل عوض می‌شود"
          />
        ) : null}

        <IdListInput
          label="آیدی ادمین‌های ربات اختصاصی"
          help="آیدی هر ادمین را جداگانه اضافه کنید. فقط روی ربات این نماینده پنل نماینده می‌بینند؛ در ربات اصلی منوی کاربر عادی می‌ماند."
          ids={form.botAdminIds}
          onChange={(next) => set("botAdminIds", next)}
        />

        <SwitchInput
          label="نماینده فعال"
          checked={form.isActive}
          onChange={(value) => set("isActive", value)}
          disabled={held}
          help={held ? SHOP_SWITCH_LOCKED : undefined}
        />

        <FormActions submitLabel="ذخیره" pending={pending} />
      </form>
    </GlassSection>
  );
}
