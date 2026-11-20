"use client";

import { useState, type FormEvent } from "react";

import { usePending } from "../../core/actions";
import { FormModal, MoneyInput, TextInput } from "../../ui/Fields";
import { Notice } from "../../ui/States";
import { FormActions } from "./Actions";
import { sendJson } from "./termsApi";
import { MAX_LEVEL_TITLE, levelError, percentError, percentFrom, wholeNumber, type LevelDraft } from "./termsLogic";
import type { DiscountLevel, LevelBody } from "./termsTypes";

const LEVELS_PATH = "/api/panel/reseller-levels";

function draftOf(level: DiscountLevel | null): LevelDraft {
  return level ? { title: level.title, minimum: String(level.min_monthly_amount), percent: String(level.discount_percent) } : { title: "", minimum: "", percent: "" };
}

function bodyOf(draft: LevelDraft): LevelBody {
  return { title: draft.title.trim(), min_monthly_amount: wholeNumber(draft.minimum) ?? 0, discount_percent: percentFrom(draft.percent) };
}

function LevelForm({ level, onDone, onClose }: { level: DiscountLevel | null; onDone: () => void; onClose: () => void }) {
  const [draft, setDraft] = useState<LevelDraft>(() => draftOf(level));
  const [refusal, setRefusal] = useState<string | null>(null);
  const { pending, track } = usePending();
  const problem = levelError(draft);
  const change = (patch: Partial<LevelDraft>) => {
    setRefusal(null);
    setDraft((current) => ({ ...current, ...patch }));
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (problem) return;
    void track(async () => {
      const result = level ? await sendJson("PUT", `${LEVELS_PATH}/${level.id}`, bodyOf(draft)) : await sendJson("POST", LEVELS_PATH, bodyOf(draft));
      if (result.ok) {
        onDone();
        onClose();
      } else {
        setRefusal(result.message);
      }
    });
  };

  return (
    <form className="flex flex-col gap-4" onSubmit={submit}>
      <TextInput label="عنوان سطح" value={draft.title} onChange={(title) => change({ title })} maxLength={MAX_LEVEL_TITLE} required placeholder="مثلاً نقره‌ای" />
      <MoneyInput label="حداقل خرید ماهانه (تومان)" value={draft.minimum} onChange={(minimum) => change({ minimum })} required help="مجموع قیمت مالک فروش‌های قطعی‌شدهٔ نماینده در یک ماه شمسی" />
      <TextInput label="درصد تخفیف" value={draft.percent} onChange={(percent) => change({ percent })} required ltr maxLength={3} help={draft.percent ? (percentError(draft.percent) ?? undefined) : "عددی صحیح از ۰ تا ۱۰۰"} />
      {refusal ? (
        <Notice tone="danger" title="ذخیره انجام نشد">
          {refusal}
        </Notice>
      ) : null}
      <FormActions submitLabel="ذخیرهٔ سطح" pending={pending} disabled={Boolean(problem)} />
    </form>
  );
}

/** Add a level, or edit one when `level` is given. */
export function LevelDialog({ open, level, onClose, onDone }: { open: boolean; level: DiscountLevel | null; onClose: () => void; onDone: () => void }) {
  return (
    <FormModal isOpen={open} onOpenChange={(next) => !next && onClose()} title={level ? "ویرایش سطح تخفیف" : "سطح تخفیف تازه"} size="md">
      {open ? <LevelForm key={level?.id ?? "new"} level={level} onDone={onDone} onClose={onClose} /> : null}
    </FormModal>
  );
}
