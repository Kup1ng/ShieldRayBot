"use client";

import { Chip, TextArea } from "@heroui/react";
import { useId, useState } from "react";

import { api } from "../../core/api";
import { money, num } from "../../core/format";
import { confirmAction } from "../../core/telegram";
import { failureText, useMini } from "../../state/store";
import { ActionButton } from "../../ui/ActionButton";
import { SheetLoad } from "./SheetStates";
import type { CancellationOffer, CancellationRow } from "./types";
import { useLoad } from "./useLoad";

const REASON_MAX = 1000;
const REOPENABLE = new Set(["rejected", "withdrawn"]);

function StatusCard({ row }: { row: CancellationRow }) {
  return (
    <section className="inset-tile flex flex-col gap-2 rounded-lg p-4" aria-label="وضعیت درخواست لغو">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-foreground">وضعیت درخواست</h3>
        <Chip size="sm" variant="soft" color={row.status === "approved" ? "success" : REOPENABLE.has(row.status) ? "danger" : "warning"}>
          <Chip.Label>{row.label}</Chip.Label>
        </Chip>
      </div>
      {row.refund_amount === null || row.refund_amount === undefined ? null : (
        <p className="text-sm text-foreground/80">
          اعتبار برگشتی: <bdi className="num font-semibold">{money(row.refund_amount)}</bdi>
        </p>
      )}
      {row.operator_note ? <p className="text-sm whitespace-pre-line text-foreground/80">{row.operator_note}</p> : null}
    </section>
  );
}

/** The line under the offer: who decides the amount and when it reaches the wallet. */
export function offerText(offer: CancellationOffer): string {
  if (offer.refund === "none") return "با لغو این سرویس مبلغی برنمی‌گردد.";
  const amount = offer.quote ? money(offer.quote.amount) : null;
  if (offer.auto) {
    return amount
      ? `با ثبت درخواست، سرویس همان لحظه لغو و ${amount} به کیف پول همین فروشگاه برمی‌گردد.`
      : "با ثبت درخواست، سرویس لغو و مبلغ برگشتی به کیف پول همین فروشگاه واریز می‌شود.";
  }
  return amount
    ? `مبلغ پیشنهادی ${amount} است؛ اپراتور مبلغ نهایی را تعیین می‌کند و پس از تأیید به کیف پول برمی‌گردد.`
    : "مبلغ برگشتی را اپراتور تعیین می‌کند و پس از تأیید به کیف پول برمی‌گردد.";
}

/** The question before posting: an automatic refund cancels the service at once. */
export function confirmText(offer: CancellationOffer | null): string {
  if (offer?.auto) return "سرویس همین حالا لغو و غیرفعال می‌شود. ادامه می‌دهید؟";
  return "درخواست لغو این سرویس ثبت شود؟ سرویس تا تأیید اپراتور فعال می‌ماند.";
}

function OfferCard({ offer }: { offer: CancellationOffer }) {
  const quote = offer.quote;
  return (
    <section className="inset-tile flex flex-col gap-2 rounded-lg p-4" aria-label="مبلغ برگشتی">
      {quote && offer.refund !== "none" ? (
        <p className="text-sm text-foreground">
          مبلغ برگشتی: <bdi className="num font-semibold">{money(quote.amount)}</bdi>
          {offer.refund === "remaining" ? <span className="text-muted"> (از {money(quote.paid_amount)}، {num(quote.remaining_percent)}٪ باقی‌مانده)</span> : null}
        </p>
      ) : null}
      {offer.fee_percent > 0 && offer.refund !== "none" ? <p className="text-xs text-muted">کارمزد لغو: {num(offer.fee_percent)}٪</p> : null}
      <p className="text-xs leading-6 text-muted">{offerText(offer)}</p>
    </section>
  );
}

function RequestForm({ serviceId, offer, onSubmitted }: { serviceId: number; offer: CancellationOffer | null; onSubmitted: () => void }) {
  const { run, busy, notify } = useMini();
  const [reason, setReason] = useState("");
  const fieldId = useId();
  const key = `cancel:${serviceId}`;
  const text = reason.trim();

  const submit = () => {
    if (!text) return;
    void run(key, async () => {
      const ok = await confirmAction(confirmText(offer));
      if (!ok) return;
      try {
        await api(`/api/mini/service/${serviceId}/cancellation`, { method: "POST", body: { reason: text } });
        notify("درخواست ثبت شد");
        setReason("");
        onSubmitted();
      } catch (err) {
        notify(failureText(err, "نتیجهٔ ثبت درخواست مشخص نشد؛ وضعیت لغو را دوباره بررسی کنید."), "err");
      }
    });
  };

  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <label htmlFor={fieldId} className="text-sm font-medium text-foreground">
        دلیل لغو
      </label>
      <TextArea id={fieldId} value={reason} onChange={(event) => setReason(event.target.value)} rows={4} maxLength={REASON_MAX} required fullWidth className="resize-none" />
      <ActionButton type="submit" tone="danger" fullWidth isPending={busy(key)} isDisabled={!text} icon="solar:close-circle-bold">
        ثبت درخواست لغو
      </ActionButton>
    </form>
  );
}

/** The cancellation request of one service: what is on file, and a form while a new one may be made. */
export function CancellationSheet({ serviceId, onChanged }: { serviceId: number; onChanged: () => void }) {
  const { state, reload } = useLoad(() =>
    api<{ request: CancellationRow | null; offer?: CancellationOffer }>(`/api/mini/service/${serviceId}/cancellation`),
  );
  return (
    <div className="flex flex-col gap-4">
      <SheetLoad state={state} onRetry={() => reload()}>
        {({ request: row, offer = null }) => (
          <>
            {row ? <StatusCard row={row} /> : null}
            {(!row || REOPENABLE.has(row.status)) && offer ? <OfferCard offer={offer} /> : null}
            {(!row || REOPENABLE.has(row.status)) && offer && !offer.can_request ? (
              <p className="text-sm text-danger" role="status">{offer.blocked_reason || "لغو این سرویس الان ممکن نیست."}</p>
            ) : null}
            {(!row || REOPENABLE.has(row.status)) && (!offer || offer.can_request) ? (
              <RequestForm
                serviceId={serviceId}
                offer={offer}
                onSubmitted={() => {
                  reload();
                  onChanged();
                }}
              />
            ) : null}
          </>
        )}
      </SheetLoad>
    </div>
  );
}
