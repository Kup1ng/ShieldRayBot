"use client";

import { Button } from "@heroui/react";
import { useState, type FormEvent } from "react";

import { run } from "../../core/actions";
import { fa } from "../../core/format";
import { FormGrid, MoneyInput, SwitchInput, TextInput } from "../../ui/Fields";
import { GlassSection } from "../../ui/Page";
import { programDraft, programFields, type ProgramDraft } from "./discountRuleFields";
import type { CouponProgramRow, DiscountRulesData } from "./discountRulesTypes";

const COUPONS_PATH = "/discount-rules/coupons";
const MAX_MONTHLY_CAP_FIELD = 1_000_000;

type Limits = Pick<DiscountRulesData, "max_coupon_percent" | "max_coupon_days" | "report_days">;

/** «۱۲ صادر شده · ۴ استفاده‌شده در ۳۰ روز اخیر». */
export function couponResultsLabel(results: CouponProgramRow["results"], reportDays: number): string {
  return `${fa(results.issued)} صادر شده · ${fa(results.used)} استفاده‌شده در ${fa(reportDays)} روز اخیر`;
}

function CouponProgramCard({ program, limits, reload }: { program: CouponProgramRow; limits: Limits; reload: () => void }) {
  const [draft, setDraft] = useState<ProgramDraft>(() => programDraft(program));
  const [pending, setPending] = useState(false);
  const set = <K extends keyof ProgramDraft>(key: K, value: ProgramDraft[K]) => setDraft((current) => ({ ...current, [key]: value }));

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    try {
      await run(`${COUPONS_PATH}/${program.trigger}`, programFields(program, draft), { success: "کوپن ذخیره شد.", refresh: reload });
    } finally {
      setPending(false);
    }
  };

  return (
    <form aria-label={program.label} className="inset-tile flex flex-col gap-4 rounded-lg p-4" onSubmit={(event) => void submit(event)}>
      <SwitchInput label={program.label} help={couponResultsLabel(program.results, limits.report_days)} checked={draft.enabled} onChange={(v) => set("enabled", v)} />
      <FormGrid>
        <TextInput label="درصد تخفیف" type="number" min={1} max={limits.max_coupon_percent} value={draft.percent} onChange={(v) => set("percent", v)} required />
        <TextInput label="مدت اعتبار (روز)" type="number" min={1} max={limits.max_coupon_days} value={draft.validDays} onChange={(v) => set("validDays", v)} required />
        <MoneyInput label="سقف تخفیف" value={draft.maxDiscount} onChange={(v) => set("maxDiscount", v)} help="خالی یعنی بدون سقف." />
        <MoneyInput label="حداقل مبلغ خرید" value={draft.minPurchase} onChange={(v) => set("minPurchase", v)} />
        {program.has_monthly_cap ? (
          <TextInput label="سقف ماهانه" type="number" min={1} max={MAX_MONTHLY_CAP_FIELD} value={draft.monthlyCap} onChange={(v) => set("monthlyCap", v)} help="خالی یعنی بدون سقف." />
        ) : null}
        {program.has_inactive_days ? (
          <TextInput label="روز بدون خرید" type="number" min={1} max={limits.max_coupon_days} value={draft.inactiveDays} onChange={(v) => set("inactiveDays", v)} required help="بعد از این‌همه روز بدون خرید، کوپن برای مشتری صادر می‌شود." />
        ) : null}
      </FormGrid>
      <div>
        <Button type="submit" variant="outline" isPending={pending} aria-label={`ذخیرهٔ ${program.label}`} className="!h-10 !rounded-lg px-6">
          ذخیره
        </Button>
      </div>
    </form>
  );
}

/** The four personal coupon programs, each saved on its own. */
export function CouponPrograms({ data, reload }: { data: DiscountRulesData; reload: () => void }) {
  const limits: Limits = { max_coupon_percent: data.max_coupon_percent, max_coupon_days: data.max_coupon_days, report_days: data.report_days };
  return (
    <GlassSection title="کوپن‌های شخصی" description="کوپنی که ربات برای هر مشتری صادر می‌کند. هر برنامه جدا ذخیره می‌شود و روشن یا خاموش‌شدنش با دکمهٔ ذخیره اعمال می‌شود.">
      <div className="grid gap-3 lg:grid-cols-2">
        {data.programs.map((program) => (
          <CouponProgramCard key={`${program.trigger}:${JSON.stringify(programDraft(program))}`} program={program} limits={limits} reload={reload} />
        ))}
      </div>
    </GlassSection>
  );
}
