"use client";

import { Button, toast } from "@heroui/react";
import { useState } from "react";

import { confirm } from "../../core/confirm";
import { useJson, useUrlFlash } from "../../core/data";
import { fa, faId, formatDateTime, toman } from "../../core/format";
import { PanelShell } from "../../layout/PanelShell";
import { Ltr, StatusChip } from "../../ui/Data";
import { GlassSection, PageHeader } from "../../ui/Page";
import { SectionTabs } from "../../ui/SectionTabs";
import { EmptyBlock, Loadable } from "../../ui/States";
import { RESELLER_TABS } from "./labels";
import { sendJson, toastFailure } from "./termsApi";
import { CHARGE_KIND_LABELS } from "./termsLogic";
import type { ChargesAnswer, ReviewCharge } from "./termsTypes";

const REVIEW_PATH = "/api/panel/reseller-charges/review";
const CONFLICT = 409;

export type Decision = "settle" | "refund";

const DECISION_LABELS: Record<Decision, string> = {
  settle: "سرویس در پنل اعمال شده (قطعی شود)",
  refund: "اعمال نشده (برگشت به کیف پول نماینده)",
};

/** What the confirmation says about the money before a decision is sent. */
export function decisionAsk(decision: Decision, charge: ReviewCharge): { title: string; description: string; confirmLabel: string; tone: "accent" | "warning" } {
  const amount = toman(charge.charged_amount);
  const order = charge.order_id === null ? "" : ` سفارش ${fa(charge.order_id)}`;
  if (decision === "settle") {
    return {
      title: "قطعی کردن هزینه؟",
      description: `تأیید می‌کنید که تغییر${order} در پنل اعمال شده است. ${amount} که از کیف پول ${charge.reseller_name} کم شده، قطعی می‌ماند و در خرید ماهانهٔ او حساب می‌شود.`,
      confirmLabel: "قطعی شود",
      tone: "accent",
    };
  }
  return {
    title: "برگرداندن هزینه به نماینده؟",
    description: `تأیید می‌کنید که تغییر${order} در پنل اعمال نشده است. ${amount} به کیف پول ${charge.reseller_name} برمی‌گردد و این فروش در خرید ماهانه حساب نمی‌شود. فقط وقتی بزنید که در پنل بررسی کرده‌اید و تغییر اعمال نشده است.`,
    confirmLabel: "برگشت به کیف پول",
    tone: "warning",
  };
}

const STATUS_LABELS: Record<string, string> = { review: "نتیجه نامعلوم", reserved: "ناتمام مانده" };

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex min-w-32 flex-col gap-0.5">
      <span className="text-xs text-muted">{label}</span>
      <span className="text-sm font-medium text-foreground">{children}</span>
    </div>
  );
}

function ChargeCard({ charge, busy, onDecide }: { charge: ReviewCharge; busy: boolean; onDecide: (decision: Decision) => void }) {
  return (
    <li className="inset-tile flex flex-col gap-4 rounded-lg p-4">
      <div className="flex flex-wrap items-center gap-2">
        <a href={`/resellers/${charge.reseller_id}/edit`} className="text-sm font-semibold text-foreground underline-offset-4 hover:underline">
          {charge.reseller_name}
        </a>
        <StatusChip color="warning">{STATUS_LABELS[charge.status] ?? charge.status}</StatusChip>
        <StatusChip color="default">{CHARGE_KIND_LABELS[charge.kind] ?? charge.kind}</StatusChip>
      </div>
      <div className="flex flex-wrap gap-x-6 gap-y-3">
        <Field label="سفارش">{charge.order_id === null ? "—" : <Ltr>{`#${faId(charge.order_id)}`}</Ltr>}</Field>
        <Field label="قیمت مالک">
          <Ltr>{toman(charge.list_amount)}</Ltr>
        </Field>
        <Field label="تخفیف">
          <Ltr>{`${fa(charge.percent)}٪`}</Ltr>
        </Field>
        <Field label="کسرشده از کیف پول">
          <Ltr>{toman(charge.charged_amount)}</Ltr>
        </Field>
        <Field label="زمان">{formatDateTime(charge.created_at)}</Field>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" className="!h-auto min-h-11 !rounded-lg py-2 whitespace-normal" isDisabled={busy} onPress={() => onDecide("settle")}>
          {DECISION_LABELS.settle}
        </Button>
        <Button variant="danger-soft" className="!h-auto min-h-11 !rounded-lg py-2 whitespace-normal" isDisabled={busy} onPress={() => onDecide("refund")}>
          {DECISION_LABELS.refund}
        </Button>
      </div>
    </li>
  );
}

function ChargesList({ charges, reload }: { charges: ReviewCharge[]; reload: () => void }) {
  const [busyId, setBusyId] = useState<number | null>(null);

  const decide = async (charge: ReviewCharge, decision: Decision) => {
    if (busyId !== null) return;
    const ask = decisionAsk(decision, charge);
    if (!(await confirm(ask.title, { description: ask.description, confirmLabel: ask.confirmLabel, tone: ask.tone }))) return;
    setBusyId(charge.id);
    try {
      const result = await sendJson("POST", `/api/panel/reseller-charges/${charge.id}/resolve`, { applied: decision === "settle" });
      if (result.ok) toast.success(decision === "settle" ? "هزینه قطعی شد" : "هزینه به کیف پول نماینده برگشت");
      else toastFailure(result);
      // Someone else (or the delivery itself) decided it first: the list shows what is still open.
      if (result.ok || result.status === CONFLICT || result.status === 0) reload();
    } finally {
      setBusyId(null);
    }
  };

  return (
    <GlassSection title="هزینه‌های منتظر تصمیم" description={`${fa(charges.length)} مورد`}>
      {charges.length ? (
        <ul aria-label="هزینه‌های منتظر تصمیم" className="flex flex-col gap-3">
          {charges.map((charge) => (
            <ChargeCard key={charge.id} charge={charge} busy={busyId !== null} onDecide={(decision) => void decide(charge, decision)} />
          ))}
        </ul>
      ) : (
        <EmptyBlock icon="solar:check-circle-linear" title="هزینه‌ای منتظر تصمیم نیست" description="وقتی نتیجهٔ ساخت یا تمدید سرویس در پنل معلوم نباشد، هزینهٔ آن فروش اینجا می‌ماند تا شما بررسی کنید." />
      )}
    </GlassSection>
  );
}

export function ReviewChargesPage() {
  useUrlFlash();
  const state = useJson<ChargesAnswer>(REVIEW_PATH);
  return (
    <PanelShell title="هزینه‌های منتظر تصمیم">
      <Loadable state={state} rows={3} height="h-28">
        {(data) => (
          <>
            <PageHeader icon="solar:hourglass-bold" tone="yellow" title="هزینه‌های منتظر تصمیم" description="فروش‌هایی که نتیجهٔ آن‌ها در پنل معلوم نشد" />
            <SectionTabs label="نمایندگی" items={RESELLER_TABS} active="charges" />
            <ChargesList charges={data.charges} reload={state.reload} />
          </>
        )}
      </Loadable>
    </PanelShell>
  );
}
