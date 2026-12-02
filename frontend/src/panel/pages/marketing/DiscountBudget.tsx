"use client";

import { Button } from "@heroui/react";
import { useState, type FormEvent } from "react";

import { run } from "../../core/actions";
import { fa, toman } from "../../core/format";
import { MoneyInput } from "../../ui/Fields";
import { GlassSection, StatTile } from "../../ui/Page";
import type { DiscountRulesData } from "./discountRulesTypes";

const BUDGET_PATH = "/discount-rules/budget";

/** «۴۰٪ از سقف» for a limited budget; an unlimited one has no share to show. */
export function budgetShare(budget: DiscountRulesData["budget"]): string | null {
  if (budget.monthly <= 0) return null;
  return `${fa(Math.min(100, Math.round((budget.used / budget.monthly) * 100)))}٪ از سقف`;
}

/** The month's cap on what the automatic rules may give away, and how much of it is used. */
export function DiscountBudget({ budget, reload }: { budget: DiscountRulesData["budget"]; reload: () => void }) {
  const [monthly, setMonthly] = useState(String(budget.monthly));
  const [pending, setPending] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    try {
      await run(BUDGET_PATH, { monthly_budget: monthly || "0" }, { success: "بودجه ذخیره شد.", refresh: reload });
    } finally {
      setPending(false);
    }
  };

  return (
    <GlassSection title="بودجهٔ ماهانه" description="سقف تخفیفی که قانون‌های خودکار در هر ماه شمسی می‌دهند.">
      <div className="grid gap-3 sm:grid-cols-2">
        <StatTile icon="solar:wallet-money-bold" tone="orange" label="تخفیف داده‌شده در این ماه" value={<bdi>{toman(budget.used)}</bdi>} hint={budgetShare(budget) ?? undefined} />
        <StatTile icon="solar:shield-check-bold" tone="teal" label="سقف ماهانه" value={budget.monthly > 0 ? <bdi>{toman(budget.monthly)}</bdi> : "بدون سقف"} />
      </div>
      <form className="flex flex-col gap-4" onSubmit={(event) => void submit(event)}>
        <MoneyInput label="سقف ماهانه (تومان)" value={monthly} onChange={setMonthly} required help="۰ یعنی بدون سقف." />
        <div>
          <Button type="submit" variant="outline" isPending={pending} className="!h-10 !rounded-lg px-6">
            ذخیرهٔ بودجه
          </Button>
        </div>
      </form>
    </GlassSection>
  );
}
