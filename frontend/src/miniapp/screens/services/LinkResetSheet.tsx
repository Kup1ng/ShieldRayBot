"use client";

/** «تغییر لینک اشتراک»: the customer replaces a service's subscription link; the old one stops working. */

import { useState } from "react";

import { CopyTextButton } from "@/components/ui/CopyFeedback";

import { api } from "../../core/api";
import { num, safeUrl } from "../../core/format";
import { confirmAction } from "../../core/telegram";
import { failureText, useMini } from "../../state/store";
import { ActionButton } from "../../ui/ActionButton";
import { SheetLoad } from "./SheetStates";
import type { LinkResetOffer, LinkResetOutcome } from "./types";
import { useLoad } from "./useLoad";

export const LINK_RESET_CONFIRM = "لینک فعلی همین حالا از کار می‌افتد و در همهٔ برنامه‌هایی که از آن استفاده می‌کنند باید لینک جدید را وارد کنید. این کار برگشت‌پذیر نیست. ادامه می‌دهید؟";
export const LINK_RESET_UNKNOWN = "نتیجهٔ تغییر لینک مشخص نشد؛ چند دقیقهٔ دیگر لینک اشتراک سرویس را دوباره ببینید و بعد تلاش کنید.";
const PENDING_TEXT = "تغییر لینک هنوز کامل نشده؛ چند دقیقهٔ دیگر لینک اشتراک سرویس را دوباره ببینید.";

/** What the offer says before the customer decides. */
export function offerLines(offer: LinkResetOffer): string[] {
  const lines = ["با تغییر لینک، یک لینک اشتراک تازه ساخته می‌شود و لینک فعلی دیگر کار نمی‌کند. این کار برگشت‌پذیر نیست."];
  lines.push(offer.left > 0 ? `تعداد تغییر باقی‌مانده: ${num(offer.left)}` : "سقف تغییر لینک این سرویس پر شده است.");
  return lines;
}

function NewLink({ url }: { url: string }) {
  return (
    <section className="inset-tile flex flex-col gap-3 rounded-lg p-4" aria-label="لینک جدید اشتراک">
      <h3 className="text-sm font-semibold text-foreground">لینک جدید اشتراک</h3>
      <bdi dir="ltr" className="block text-start text-xs leading-5 break-all text-foreground/80">
        {url}
      </bdi>
      <p className="text-xs leading-6 text-muted">لینک قبلی دیگر کار نمی‌کند؛ لینک جدید را در برنامهٔ اتصال خود وارد کنید.</p>
      <div>
        <CopyTextButton value={url} ariaLabel="کپی لینک جدید">
          کپی لینک
        </CopyTextButton>
      </div>
    </section>
  );
}

function ResetAction({ serviceId, offer, onChanged }: { serviceId: number; offer: LinkResetOffer; onChanged: () => void }) {
  const { run, busy, notify } = useMini();
  const [link, setLink] = useState("");
  const [unclear, setUnclear] = useState(false);
  const key = `link-reset:${serviceId}`;

  const submit = () =>
    void run(key, async () => {
      if (!(await confirmAction(LINK_RESET_CONFIRM))) return;
      try {
        const outcome = await api<LinkResetOutcome>(`/api/mini/service/${serviceId}/link-reset`, { method: "POST" });
        const url = safeUrl(outcome.subscription_url);
        if (outcome.status === "done" && url) {
          setLink(url);
          notify("لینک اشتراک عوض شد");
        } else {
          setUnclear(true);
          notify(PENDING_TEXT, "err");
        }
        onChanged();
      } catch (err) {
        notify(failureText(err, LINK_RESET_UNKNOWN), "err");
        // A lost reply may still have changed the link: show what the server has now.
        onChanged();
      }
    });

  if (link) return <NewLink url={link} />;
  if (unclear) return <p role="status" className="text-sm leading-6 text-foreground/80">{PENDING_TEXT}</p>;
  return (
    <ActionButton tone="danger" fullWidth isPending={busy(key)} isDisabled={offer.left <= 0} icon="solar:link-round-bold" onPress={submit}>
      تغییر لینک
    </ActionButton>
  );
}

/** The link change of one service: what it does, how many changes are left, and the button. */
export function LinkResetSheet({ serviceId, onChanged }: { serviceId: number; onChanged: () => void }) {
  const { state, reload } = useLoad(() => api<LinkResetOffer>(`/api/mini/service/${serviceId}/link-reset`));
  return (
    <div className="flex flex-col gap-4">
      <SheetLoad state={state} compact onRetry={() => reload()}>
        {(offer) =>
          offer.offered ? (
            <>
              <section className="inset-tile flex flex-col gap-2 rounded-lg p-4" aria-label="توضیح تغییر لینک">
                {offerLines(offer).map((line) => (
                  <p key={line} className="text-sm leading-6 text-foreground/80">
                    {line}
                  </p>
                ))}
              </section>
              <ResetAction serviceId={serviceId} offer={offer} onChanged={onChanged} />
            </>
          ) : (
            <p role="status" className="text-sm leading-6 text-foreground/80">
              تغییر لینک برای این سرویس فعال نیست.
            </p>
          )
        }
      </SheetLoad>
    </div>
  );
}
