"use client";

import { useState, type FormEvent } from "react";

import { run } from "../../core/actions";
import { CheckGroup, FormGrid, FormSection, MoneyInput, SelectInput, TextInput } from "../../ui/Fields";
import { FormActions } from "../catalog/PlanParts";
import {
  AUDIENCE_DAYS_LABELS,
  AUDIENCE_REPEAT,
  draftFromRule,
  draftProblem,
  emptyDraft,
  ruleFields,
  type RuleDraft,
} from "./discountRuleFields";
import type { DiscountRuleRow, DiscountRulesData } from "./discountRulesTypes";

export const RULES_PATH = "/discount-rules/rules";

const MODES = [
  { id: "percent", label: "درصدی" },
  { id: "fixed", label: "مبلغ ثابت" },
];
const MAX_COUNT_FIELD = 1_000_000;
const MAX_DAYS_FIELD = 3650;
const MAX_PRIORITY_FIELD = 1000;

type Setter = <K extends keyof RuleDraft>(key: K, value: RuleDraft[K]) => void;
type Options = Pick<DiscountRulesData, "audiences" | "events" | "plans" | "max_percent">;

function WhoSection({ draft, set, options }: { draft: RuleDraft; set: Setter; options: Options }) {
  const daysLabel = AUDIENCE_DAYS_LABELS[draft.audience];
  const planOptions = options.plans.map((plan) => ({ id: String(plan.id), label: plan.is_active ? plan.label : `${plan.label} (غیرفعال)` }));
  return (
    <FormSection title="مشتری و خرید" description="قانون فقط برای خریدی اعمال می‌شود که همهٔ شرط‌های این بخش را داشته باشد.">
      <TextInput label="نام قانون" value={draft.name} onChange={(v) => set("name", v)} required maxLength={128} />
      <SelectInput label="مشتری" value={draft.audience} onChange={(v) => set("audience", v)} options={options.audiences} />
      {draft.audience === AUDIENCE_REPEAT ? (
        <TextInput label="حداقل تعداد خرید قبلی" type="number" min={1} value={draft.minPurchases} onChange={(v) => set("minPurchases", v)} required />
      ) : null}
      {daysLabel ? <TextInput label={daysLabel} type="number" min={1} max={MAX_DAYS_FIELD} value={draft.audienceDays} onChange={(v) => set("audienceDays", v)} required /> : null}
      <CheckGroup label="نوع خرید" options={options.events} selected={draft.events} onChange={(v) => set("events", v)} />
      <CheckGroup
        label="پلن‌ها"
        help="اگر هیچ پلنی انتخاب نشود، قانون برای همهٔ پلن‌ها اعمال می‌شود."
        options={planOptions}
        selected={draft.planIds}
        onChange={(v) => set("planIds", v)}
        columns
        empty="هنوز پلنی تعریف نشده است."
      />
    </FormSection>
  );
}

function ReductionSection({ draft, set, maxPercent }: { draft: RuleDraft; set: Setter; maxPercent: number }) {
  return (
    <FormSection title="میزان تخفیف" description={`قانون هیچ‌وقت قیمت را پایین‌تر از بهای تمام‌شدهٔ فروشگاه نمی‌برد و بیشتر از ${maxPercent.toLocaleString("fa-IR")}٪ قیمت را کم نمی‌کند.`}>
      <FormGrid>
        <SelectInput label="نوع تخفیف" value={draft.mode} onChange={(v) => set("mode", v === "fixed" ? "fixed" : "percent")} options={MODES} />
        {draft.mode === "percent" ? (
          <TextInput label="درصد تخفیف" type="number" step={0.01} min={0} max={maxPercent} value={draft.percent} onChange={(v) => set("percent", v)} required help="تا دو رقم اعشار، مثلاً ۱۲٫۵" />
        ) : (
          <MoneyInput label="مبلغ تخفیف" value={draft.fixedAmount} onChange={(v) => set("fixedAmount", v)} required />
        )}
        <MoneyInput label="سقف تخفیف هر سفارش" value={draft.maxPerOrder} onChange={(v) => set("maxPerOrder", v)} help="خالی یعنی بدون سقف." />
        <MoneyInput label="حداقل مبلغ خرید" value={draft.minOrderAmount} onChange={(v) => set("minOrderAmount", v)} />
      </FormGrid>
    </FormSection>
  );
}

function LimitsSection({ draft, set }: { draft: RuleDraft; set: Setter }) {
  return (
    <FormSection title="محدودیت‌ها" description="اگر چند قانون با هم جور شوند فقط یکی اعمال می‌شود؛ عدد اولویت بزرگ‌تر یعنی اولویت بالاتر.">
      <FormGrid>
        <TextInput label="سقف استفاده برای هر مشتری" type="number" min={1} max={MAX_COUNT_FIELD} value={draft.customerMaxCount} onChange={(v) => set("customerMaxCount", v)} help="خالی یعنی بدون محدودیت." />
        <TextInput label="سقف کل استفاده" type="number" min={1} max={MAX_COUNT_FIELD} value={draft.maxUses} onChange={(v) => set("maxUses", v)} help="خالی یعنی بدون محدودیت." />
        <TextInput label="مدت اعتبار (روز)" type="number" min={1} max={MAX_DAYS_FIELD} value={draft.validDays} onChange={(v) => set("validDays", v)} help="از لحظهٔ ذخیره حساب می‌شود؛ خالی یعنی بدون پایان." />
        <TextInput label="اولویت" type="number" min={0} max={MAX_PRIORITY_FIELD} value={draft.priority} onChange={(v) => set("priority", v)} required help="۰ تا ۱۰۰۰" />
      </FormGrid>
    </FormSection>
  );
}

/** The create and edit form of one rule; a saved edit posts the same fields as a new rule. */
export function DiscountRuleForm({ rule, options, onSaved, onCancel }: { rule: DiscountRuleRow | null; options: Options; onSaved: () => void; onCancel: () => void }) {
  const [draft, setDraft] = useState<RuleDraft>(() => (rule ? draftFromRule(rule) : emptyDraft(options.events.map((event) => event.id))));
  const [problem, setProblem] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const set: Setter = (key, value) => setDraft((current) => ({ ...current, [key]: value }));

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (pending) return;
    const found = draftProblem(draft);
    setProblem(found);
    if (found) return;
    setPending(true);
    try {
      const path = rule ? `${RULES_PATH}/${rule.id}` : RULES_PATH;
      const result = await run(path, ruleFields(draft), { success: rule ? "قانون ذخیره شد." : "قانون ساخته شد." });
      if (result?.ok) onSaved();
    } finally {
      setPending(false);
    }
  };

  return (
    <form className="flex flex-col gap-4" onSubmit={(event) => void submit(event)}>
      <WhoSection draft={draft} set={set} options={options} />
      <ReductionSection draft={draft} set={set} maxPercent={options.max_percent} />
      <LimitsSection draft={draft} set={set} />
      {problem ? (
        <p role="alert" className="text-sm text-danger">
          {problem}
        </p>
      ) : null}
      <FormActions submitLabel={rule ? "ذخیرهٔ قانون" : "ساخت قانون"} pending={pending} onCancel={onCancel} />
    </form>
  );
}
