"use client";

import { Button, toast } from "@heroui/react";
import { useState, type FormEvent } from "react";

import { Icon } from "@/icons/Icon";

import { usePending } from "../../core/actions";
import { useJson } from "../../core/data";
import { fa, toman } from "../../core/format";
import { CheckGroup, SelectInput, SubmitButton, TextInput } from "../../ui/Fields";
import { GlassSection, PageHeader } from "../../ui/Page";
import { SettingsRow } from "../../ui/SettingsRow";
import { Notice, Loadable } from "../../ui/States";
import { StandingSummary } from "./StandingSummary";
import { sendJson } from "./termsApi";
import { MODE_LABELS, SCOPE_LABELS, percentError, planIdsFrom, termsBody, termsError, type TermsDraft } from "./termsLogic";
import type { DiscountMode, PlanScope, ShopTerms, TermsPlan } from "./termsTypes";

const termsPath = (shopId: number) => `/api/panel/resellers/${shopId}/terms`;
const MODE_OPTIONS = (Object.keys(MODE_LABELS) as DiscountMode[]).map((id) => ({ id, label: MODE_LABELS[id] }));
const SCOPE_OPTIONS = (Object.keys(SCOPE_LABELS) as PlanScope[]).map((id) => ({ id, label: SCOPE_LABELS[id] }));

function planLabel(plan: TermsPlan): string {
  return `${plan.name} — ${toman(plan.price)}${plan.is_trial ? " (آزمایشی)" : ""}`;
}

function initialDraft(terms: ShopTerms): TermsDraft {
  return { mode: terms.discount_mode, percent: String(terms.discount_percent), scope: terms.plan_scope, selected: terms.selected_plan_ids };
}

function TermsForm({ terms, onSaved }: { terms: ShopTerms; onSaved: () => void }) {
  const [draft, setDraft] = useState<TermsDraft>(() => initialDraft(terms));
  const [refusal, setRefusal] = useState<string | null>(null);
  const { pending, track } = usePending();
  const problem = termsError(draft);
  const change = (patch: Partial<TermsDraft>) => {
    setRefusal(null);
    setDraft((current) => ({ ...current, ...patch }));
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (problem) return;
    void track(async () => {
      const result = await sendJson<ShopTerms>("PUT", termsPath(terms.reseller_id), termsBody(draft));
      if (result.ok) {
        toast.success("شرایط فروش نماینده ذخیره شد");
        onSaved();
      } else {
        setRefusal(result.message);
      }
    });
  };

  return (
    <form className="flex flex-col gap-4" onSubmit={submit}>
      <SelectInput
        label="نوع تخفیف"
        value={draft.mode}
        onChange={(mode) => change({ mode: mode as DiscountMode })}
        options={MODE_OPTIONS}
        help={draft.mode === "level" ? "درصد از سطح‌های ماهانهٔ صفحهٔ «سطح‌های تخفیف» و خریدهای همین ماه شمسی می‌آید." : "همیشه همین درصد از قیمت مالک کم می‌شود."}
      />
      {draft.mode === "fixed" ? (
        <TextInput
          label="درصد تخفیف"
          value={draft.percent}
          onChange={(percent) => change({ percent })}
          ltr
          maxLength={3}
          help={percentError(draft.percent) ?? "عددی صحیح از ۰ تا ۱۰۰"}
        />
      ) : null}
      <SelectInput label="پلن‌های قابل فروش" value={draft.scope} onChange={(scope) => change({ scope: scope as PlanScope })} options={SCOPE_OPTIONS} help="نماینده فقط پلن‌های فروش مالک را می‌فروشد." />
      {draft.scope === "selected" ? (
        <CheckGroup
          label="پلن‌های انتخاب‌شده"
          options={terms.plans.map((plan) => ({ id: String(plan.id), label: planLabel(plan) }))}
          selected={draft.selected.map(String)}
          onChange={(values) => change({ selected: planIdsFrom(values) })}
          empty="پلن فعالی برای انتخاب نیست"
          columns
        />
      ) : null}
      {problem && draft.scope === "selected" && draft.selected.length === 0 ? <p className="text-sm text-warning">{problem}</p> : null}
      {refusal ? (
        <Notice tone="danger" title="ذخیره انجام نشد">
          {refusal}
        </Notice>
      ) : null}
      <div>
        <SubmitButton pending={pending} isDisabled={Boolean(problem)}>
          ذخیرهٔ شرایط
        </SubmitButton>
      </div>
    </form>
  );
}

function TermsBody({ terms, reload }: { terms: ShopTerms; reload: () => void }) {
  return (
    <div className="flex flex-col gap-6">
      <GlassSection title="وضعیت این ماه" description="فقط خواندنی؛ از خریدهای قطعی‌شدهٔ این ماه شمسی (به وقت تهران) محاسبه می‌شود.">
        <StandingSummary standing={terms.standing} audience="owner" />
      </GlassSection>
      <GlassSection title="شرایط فروش" description={`تخفیفی که نماینده از قیمت مالک می‌گیرد و پلن‌هایی که می‌فروشد؛ ${fa(terms.plans.length)} پلن فعال مالک.`}>
        <TermsForm key={JSON.stringify(initialDraft(terms))} terms={terms} onSaved={reload} />
      </GlassSection>
    </div>
  );
}

/** The detail of «تخفیف و پلن‌ها» on a shop's edit page: the Owner's terms for that shop. */
export function ShopTermsDetail({ shopId, onBack }: { shopId: number; onBack: () => void }) {
  const state = useJson<ShopTerms>(termsPath(shopId));
  return (
    <>
      <PageHeader
        icon="solar:tag-price-bold"
        tone="orange"
        title="تخفیف و پلن‌ها"
        description="تخفیف خرید از مالک و پلن‌های قابل فروش این نماینده"
        actions={
          <Button variant="outline" className="!h-12 !rounded-lg" onPress={onBack}>
            <Icon name="solar:arrow-right-linear" size={20} />
            بازگشت
          </Button>
        }
      />
      <Loadable state={state} rows={5}>
        {(terms) => <TermsBody terms={terms} reload={state.reload} />}
      </Loadable>
    </>
  );
}

/** The «تخفیف و پلن‌ها» row of a shop's edit page; it opens the detail above. */
export function ShopTermsEntry({ onOpen }: { onOpen: () => void }) {
  return (
    <GlassSection title="شرایط فروش">
      <SettingsRow
        icon="solar:tag-price-bold"
        tone="orange"
        title="تخفیف و پلن‌ها"
        summary="نوع تخفیف، پلن‌های قابل فروش و وضعیت این ماه"
        onPress={onOpen}
      />
    </GlassSection>
  );
}
