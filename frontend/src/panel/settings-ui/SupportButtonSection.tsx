"use client";

import { useState, type FormEvent } from "react";

import { run, usePending } from "../core/actions";
import { SelectInput, SubmitButton, TextInput } from "../ui/Fields";
import { GlassSection } from "../ui/Page";

export type SupportChoice = { support_mode: string; support_url: string; support_url_max: number };

const MODES = [
  { id: "ticket", label: "تیکت — مشتری وارد بخش تیکت‌ها می‌شود" },
  { id: "link", label: "مستقیم — مشتری مستقیم به حساب پشتیبانی می‌رود" },
];

/** The link the field holds only matters in link mode; an empty link there is refused here, before the server says so. */
export function supportFieldsFor(mode: string, url: string): Record<string, string> {
  return { miniapp_support_mode: mode, miniapp_support_url: mode === "link" ? url.trim() : "" };
}

const SUPPORT_BUTTON_PAGE = "/tickets";

/** Where the support button is set: one place for the bot and the Mini App, so the settings only point to it. */
export function SupportButtonPointer() {
  return (
    <GlassSection title="دکمهٔ پشتیبانی" description="اینکه مشتری با زدن «پشتیبانی» وارد تیکت‌ها شود یا مستقیم به حساب پشتیبانی برود، برای ربات و مینی‌اپ یک‌جا تنظیم می‌شود.">
      <p className="text-sm text-muted">
        آن را از{" "}
        <a className="text-accent underline-offset-2 hover:underline" href={SUPPORT_BUTTON_PAGE}>
          بخش پشتیبانی
        </a>{" "}
        تنظیم کنید.
      </p>
    </GlassSection>
  );
}

/** What the «پشتیبانی» button does in the bot and the Mini App: open the ticket screen, or chat with one account. */
export function SupportButtonSection({ path, choice, reload }: { path: string; choice: SupportChoice; reload: () => void }) {
  const [mode, setMode] = useState(choice.support_mode === "link" ? "link" : "ticket");
  const [url, setUrl] = useState(choice.support_url);
  const { pending, track } = usePending();
  const missingLink = mode === "link" && !url.trim();

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (pending || missingLink) return;
    void track(async () => {
      const result = await run(path, supportFieldsFor(mode, url), { success: "دکمهٔ پشتیبانی ذخیره شد" });
      if (!result || result.ok) reload();
    });
  };

  return (
    <form onSubmit={submit} className="flex min-w-0 flex-col gap-4">
      <GlassSection title="دکمهٔ پشتیبانی" description="مشتری با زدن «پشتیبانی» در ربات و مینی‌اپ یا وارد بخش تیکت‌ها می‌شود یا مستقیم به حساب پشتیبانی شما می‌رود. یک انتخاب برای هر دو است.">
        <SelectInput label="وقتی مشتری «پشتیبانی» را می‌زند" value={mode} onChange={(next) => setMode(next === "link" ? "link" : "ticket")} options={MODES} />
        {mode === "link" ? (
          <TextInput
            label="لینک یا آیدی پشتیبان"
            ltr
            value={url}
            onChange={(next) => setUrl(next.slice(0, choice.support_url_max))}
            placeholder="https://t.me/some_support"
            maxLength={choice.support_url_max}
            required
            help="آیدی تلگرام (@some_support)، لینک t.me یا یک آدرس https. در حالت مستقیم، ثبت تیکت جدید در ربات و مینی‌اپ بسته می‌شود؛ تیکت‌های قبلی سر جایشان می‌مانند."
          />
        ) : null}
      </GlassSection>
      <div className="flex justify-end">
        <SubmitButton pending={pending} isDisabled={missingLink}>
          ذخیرهٔ دکمهٔ پشتیبانی
        </SubmitButton>
      </div>
    </form>
  );
}
