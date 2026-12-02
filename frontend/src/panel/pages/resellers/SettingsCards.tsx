"use client";

import { Button } from "@heroui/react";
import { useState, type FormEvent } from "react";

import { run, usePending } from "../../core/actions";
import { useJson } from "../../core/data";
import { Ltr, StatusChip } from "../../ui/Data";
import { SwitchInput, TextInput } from "../../ui/Fields";
import { GlassSection } from "../../ui/Page";
import { Loadable } from "../../ui/States";
import { FormActions } from "./Actions";
import type { PanelSettings } from "./types";

const SETTINGS_PATH = "/api/panel/resellers/settings";

function UrlHint({ inUse, custom, fallback }: { inUse: string; custom: boolean; fallback: string }) {
  return (
    <span className="flex flex-col gap-1">
      <span className="flex flex-wrap items-center gap-2">
        در حال استفاده: <Ltr>{inUse || "—"}</Ltr>
        <StatusChip color={custom ? "success" : "warning"}>{custom ? "اختصاصی" : "پیش‌فرض"}</StatusChip>
      </span>
      <span>
        پیش‌فرض: <Ltr>{fallback || "— تنظیم نشده —"}</Ltr>
      </span>
    </span>
  );
}

function UrlsForm({ data, onSaved }: { data: PanelSettings; onSaved: () => void }) {
  const [botUrl, setBotUrl] = useState(data.custom_panel_url);
  const [showApply, setShowApply] = useState(data.show_reseller_apply);
  const { pending, track } = usePending();

  const save = (bot: string) =>
    track(async () => {
      const result = await run("/resellers/panel-url", { reseller_panel_base_url: bot, show_reseller_apply: showApply }, { success: "تنظیمات نمایندگی ذخیره شد" });
      if (result?.ok) onSaved();
    });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void save(botUrl.trim());
  };

  const resetToDefault = () => {
    setBotUrl("");
    void save("");
  };

  return (
    <form className="flex flex-col gap-4" onSubmit={submit}>
      <SwitchInput label="نمایش درخواست نمایندگی" help="دکمه درخواست نمایندگی در منوی کاربران عادی ربات اصلی" checked={showApply} onChange={setShowApply} />
      <TextInput
        label="آدرس وب‌پنل ربات (نماینده)"
        value={botUrl}
        onChange={setBotUrl}
        ltr
        placeholder={data.default_panel_url}
        help={<UrlHint inUse={data.panel_url} custom={Boolean(data.custom_panel_url)} fallback={data.default_panel_url} />}
      />
      <div className="flex flex-wrap items-center gap-3">
        <FormActions submitLabel="ذخیره تنظیمات" pending={pending} />
        {data.custom_panel_url ? (
          <Button type="button" variant="ghost" className="!h-12 !rounded-lg" isDisabled={pending} onPress={resetToDefault}>
            بازگشت آدرس به پیش‌فرض
          </Button>
        ) : null}
      </div>
    </form>
  );
}

/** The owner's reseller settings: the panel address sent in the approval message and the apply button. */
export function OwnerCards() {
  const settings = useJson<PanelSettings>(SETTINGS_PATH);
  return (
    <GlassSection
      className="mb-6"
      title="تنظیمات نمایندگی"
      description="آدرس وب‌پنل در پیام تأیید نمایندگی ارسال می‌شود. اگر خالی بگذارید، پیش‌فرض سیستم استفاده می‌شود. نمایش درخواست نمایندگی فقط در ربات اصلی اثر دارد."
    >
      <Loadable state={settings} rows={3}>
        {(data) => <UrlsForm key={`${data.custom_panel_url}|${data.show_reseller_apply}`} data={data} onSaved={settings.reload} />}
      </Loadable>
    </GlassSection>
  );
}
