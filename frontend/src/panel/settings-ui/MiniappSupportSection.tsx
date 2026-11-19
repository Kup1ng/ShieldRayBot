"use client";

import { useState, type FormEvent } from "react";

import { run, usePending } from "../core/actions";
import { SelectInput, SubmitButton, TextInput } from "../ui/Fields";
import { GlassSection } from "../ui/Page";

export type SupportChoice = { support_mode: string; support_url: string; support_url_max: number };

const MODES = [
  { id: "ticket", label: "تیکت — صفحهٔ تیکت‌ها باز شود" },
  { id: "link", label: "لینک — گفتگو با یک حساب باز شود" },
];

/** The link the field holds only matters in link mode; an empty link there is refused here, before the server says so. */
export function supportFieldsFor(mode: string, url: string): Record<string, string> {
  return { miniapp_support_mode: mode, miniapp_support_url: mode === "link" ? url.trim() : "" };
}

/** What the Mini App's «پشتیبانی» button does: open the ticket screen, or chat with one account. */
export function MiniappSupportSection({ path, choice, reload }: { path: string; choice: SupportChoice; reload: () => void }) {
  const [mode, setMode] = useState(choice.support_mode === "link" ? "link" : "ticket");
  const [url, setUrl] = useState(choice.support_url);
  const { pending, track } = usePending();
  const missingLink = mode === "link" && !url.trim();

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (pending || missingLink) return;
    void track(async () => {
      const result = await run(path, supportFieldsFor(mode, url), { success: "تنظیمات پشتیبانی مینی‌اپ ذخیره شد" });
      if (!result || result.ok) reload();
    });
  };

  return (
    <form onSubmit={submit} className="flex min-w-0 flex-col gap-4">
      <GlassSection title="دکمهٔ پشتیبانی مینی‌اپ" description="مشتری با زدن «پشتیبانی» در مینی‌اپ یا به صفحهٔ تیکت‌ها می‌رود یا مستقیم با حساب پشتیبان شما گفتگو می‌کند.">
        <SelectInput label="حالت پشتیبانی" value={mode} onChange={(next) => setMode(next === "link" ? "link" : "ticket")} options={MODES} />
        {mode === "link" ? (
          <TextInput
            label="لینک یا آیدی پشتیبان"
            ltr
            value={url}
            onChange={(next) => setUrl(next.slice(0, choice.support_url_max))}
            placeholder="https://t.me/some_support"
            maxLength={choice.support_url_max}
            required
            help="آیدی تلگرام (@some_support)، لینک t.me یا یک آدرس https. لینک تلگرام در خود تلگرام باز می‌شود."
          />
        ) : null}
      </GlassSection>
      <div className="flex justify-end">
        <SubmitButton pending={pending} isDisabled={missingLink}>
          ذخیرهٔ پشتیبانی
        </SubmitButton>
      </div>
    </form>
  );
}
