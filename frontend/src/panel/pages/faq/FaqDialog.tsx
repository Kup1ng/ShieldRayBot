"use client";

/** Add or edit one FAQ question: text, answer, button colour, premium emoji, switch, buttons and a plain-text preview. */

import { useState, type FormEvent } from "react";

import { run, usePending } from "../../core/actions";
import { FormGrid, FormModal, SelectInput, SwitchInput, TextAreaInput, TextInput } from "../../ui/Fields";
import { GlassSection } from "../../ui/Page";
import { FormActions } from "../resellers/Actions";
import { ButtonEditor } from "../messageButtons/ButtonEditor";
import { MessagePreview } from "../messageButtons/MessagePreview";
import { draftFor, faqForm, plainAnswer, styleChoices, type FaqDraft } from "./faqForm";
import type { FaqData, FaqItem } from "./types";

const ANSWER_HELP = "می‌توانید از تگ‌های HTML تلگرام مثل <b>، <i> و <a href> استفاده کنید.";

type Props = { data: FaqData; item: FaqItem | null; onClose: () => void; onSaved: () => void };

export function FaqDialog({ data, item, onClose, onSaved }: Props) {
  const [draft, setDraft] = useState<FaqDraft>(() => draftFor(item, data));
  const { pending, track } = usePending();
  const patch = (change: Partial<FaqDraft>) => setDraft((current) => ({ ...current, ...change }));

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void track(async () => {
      const result = await run(item ? `/faq/${item.id}` : "/faq", faqForm(draft), { success: item ? "سوال ذخیره شد." : "سوال اضافه شد." });
      if (result?.ok) {
        onSaved();
        onClose();
      }
    });
  };

  return (
    <FormModal isOpen onOpenChange={(open) => !open && onClose()} title={item ? "ویرایش سوال" : "افزودن سوال"} description="سوال و پاسخ در بخش سوالات متداول ربات نمایش داده می‌شود.">
      <form className="flex flex-col gap-4" onSubmit={submit}>
        <TextInput label="سوال" value={draft.question} onChange={(question) => patch({ question })} required />
        <TextAreaInput label="پاسخ" value={draft.answer} onChange={(answer) => patch({ answer })} rows={6} required help={ANSWER_HELP} />
        <FormGrid>
          <SelectInput label="رنگ دکمهٔ سوال" value={draft.style} options={styleChoices(data).map((option) => ({ id: option.value, label: option.label }))} onChange={(style) => patch({ style })} />
          <TextInput label="شناسهٔ ایموجی پرمیوم (اختیاری)" value={draft.emojiId} onChange={(emojiId) => patch({ emojiId })} ltr placeholder="5368324170671202286" help="فقط رقم؛ خالی یعنی بدون ایموجی." />
        </FormGrid>
        <SwitchInput label="فعال" help="سوال پنهان در ربات نمایش داده نمی‌شود." checked={draft.active} onChange={(active) => patch({ active })} />
        <GlassSection title="دکمه‌ها (اختیاری)" description="زیر پاسخ نمایش داده می‌شوند.">
          <ButtonEditor data={data} rows={draft.rows} onChange={(rows) => patch({ rows })} />
        </GlassSection>
        <MessagePreview text={plainAnswer(draft.answer)} rows={draft.rows} data={data} />
        <FormActions submitLabel={item ? "ذخیرهٔ سوال" : "افزودن سوال"} pending={pending} disabled={!draft.question.trim() || !draft.answer.trim()} onCancel={onClose} />
      </form>
    </FormModal>
  );
}
