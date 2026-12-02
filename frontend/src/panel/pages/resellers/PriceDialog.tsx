"use client";

import { toast } from "@heroui/react";
import { useState, type FormEvent } from "react";

import { usePending } from "../../core/actions";
import { fa, toman } from "../../core/format";
import { Ltr } from "../../ui/Data";
import { FormModal, MoneyInput, SubmitButton } from "../../ui/Fields";
import { Notice } from "../../ui/States";
import { sendJson } from "./termsApi";
import { isBelowCost, margin, parseSalePrice } from "./termsLogic";
import type { MyPriceRow } from "./termsTypes";

export const myPricePath = (planId: number) => `/api/panel/my-prices/${planId}`;

/** What the typed sale price earns (or loses) on each sale against the shop's cost. */
function MarginNote({ value, cost }: { value: number; cost: number }) {
  const earned = margin(value, cost);
  if (isBelowCost(value, cost)) {
    return (
      <Notice tone="warning" title="زیر هزینهٔ شما">
        با این قیمت از هر فروش <Ltr>{toman(-earned)}</Ltr> ضرر می‌کنید. ذخیره مجاز است، اما مطمئن شوید همین را می‌خواهید.
      </Notice>
    );
  }
  return (
    <p className="text-sm text-muted">
      سود هر فروش: <Ltr>{toman(earned)}</Ltr>
    </p>
  );
}

function PriceForm({ row, onDone, onClose }: { row: MyPriceRow; onDone: () => void; onClose: () => void }) {
  const [raw, setRaw] = useState(String(row.sale_price));
  const [refusal, setRefusal] = useState<string | null>(null);
  const { pending, track } = usePending();
  const parsed = parseSalePrice(raw);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (parsed.value === null) return;
    const salePrice = parsed.value;
    void track(async () => {
      const result = await sendJson("PUT", myPricePath(row.plan_id), { sale_price: salePrice });
      if (result.ok) {
        toast.success("قیمت فروش ذخیره شد");
        onDone();
        onClose();
      } else {
        setRefusal(result.message);
      }
    });
  };

  return (
    <form className="flex flex-col gap-4" onSubmit={submit}>
      <p className="text-sm text-muted">
        قیمت مالک <Ltr>{toman(row.owner_price)}</Ltr> و هزینهٔ شما <Ltr>{toman(row.my_cost)}</Ltr> است؛ مشتری هرچه شما تعیین کنید می‌پردازد.
      </p>
      <MoneyInput
        label="قیمت فروش به مشتری (تومان)"
        value={raw}
        onChange={(next) => {
          setRefusal(null);
          setRaw(next);
        }}
        required
        help={parsed.error ?? undefined}
      />
      {parsed.value !== null ? <MarginNote value={parsed.value} cost={row.my_cost} /> : null}
      {refusal ? (
        <Notice tone="danger" title="ذخیره انجام نشد">
          {refusal}
        </Notice>
      ) : null}
      <div>
        <SubmitButton pending={pending} isDisabled={parsed.value === null}>
          ذخیرهٔ قیمت
        </SubmitButton>
      </div>
    </form>
  );
}

/** Set the sale price of one plan. */
export function PriceDialog({ row, onClose, onDone }: { row: MyPriceRow | null; onClose: () => void; onDone: () => void }) {
  return (
    <FormModal
      isOpen={row !== null}
      onOpenChange={(next) => !next && onClose()}
      title={row ? `قیمت فروش «${row.name}»` : "قیمت فروش"}
      description={row ? `${fa(row.duration_days)} روز` : undefined}
      size="md"
    >
      {row ? <PriceForm key={row.plan_id} row={row} onDone={onDone} onClose={onClose} /> : null}
    </FormModal>
  );
}
