"use client";

import { fa, toman } from "../../core/format";
import { Ltr } from "../../ui/Data";
import { StatTile } from "../../ui/Page";
import { monthLabel, remainingToNext, standingSentence, type StandingAudience } from "./termsLogic";
import type { Standing } from "./termsTypes";

/** Where a shop stands this Jalali month: purchases, the percent it pays now and what the next level asks. */
export function StandingSummary({
  standing,
  walletBalance,
  walletHref,
  audience = "shop",
}: {
  standing: Standing;
  walletBalance?: number;
  walletHref?: string;
  audience?: StandingAudience;
}) {
  const remaining = remainingToNext(standing);
  const levelLabel = standing.mode === "fixed" ? "درصد ثابت" : (standing.level_title ?? "بدون سطح");
  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {walletBalance !== undefined ? (
          <StatTile
            icon="solar:wallet-bold"
            tone="green"
            label="موجودی کیف پول"
            value={<Ltr>{toman(walletBalance)}</Ltr>}
            hint={walletHref ? <a href={walletHref} className="underline">شارژ کیف پول</a> : undefined}
          />
        ) : null}
        <StatTile icon="solar:cart-large-2-bold" tone="blue" label={`خرید ${monthLabel(standing.month_key)}`} value={<Ltr>{toman(standing.monthly_total)}</Ltr>} hint="قیمت مالک، فروش‌های قطعی‌شده" />
        <StatTile icon="solar:tag-price-bold" tone="orange" label="تخفیف فعلی" value={<Ltr>{`${fa(standing.percent)}٪`}</Ltr>} hint={levelLabel} />
        {remaining !== null ? (
          <StatTile icon="solar:graph-up-bold" tone="purple" label="تا سطح بعدی" value={<Ltr>{toman(remaining)}</Ltr>} hint={`${fa(standing.next_level_percent ?? 0)}٪ تخفیف`} />
        ) : null}
      </div>
      <p className="text-sm text-muted">{standingSentence(standing, audience)}</p>
    </div>
  );
}
