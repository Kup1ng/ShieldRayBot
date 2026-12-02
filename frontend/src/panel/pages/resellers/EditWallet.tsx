"use client";

import { Button } from "@heroui/react";
import { useState } from "react";

import { run } from "../../core/actions";
import type { ActionResult } from "../../core/api";
import { toman } from "../../core/format";
import { MoneyInput, TextInput } from "../../ui/Fields";
import { GlassSection } from "../../ui/Page";

const MIN_AMOUNT = 1000;
const NOTE_MAX = 200;
const CONFIRM_TEXT = "موجودی کیف پول این نماینده مطابق مبلغ و نوع انتخاب‌شده تغییر کند؟";

type Mode = "credit" | "debit";

/** Amount, note and «کاهش» / «افزایش»; the page's nonce makes a repeated submit move money once. */
function WalletForm({ shopId, nonce, onSettled }: { shopId: number; nonce: string; onSettled: (result: ActionResult | null) => void }) {
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const [pending, setPending] = useState<Mode | null>(null);
  const valid = Number(amount) >= MIN_AMOUNT;

  const submit = async (mode: Mode) => {
    if (!valid) return;
    setPending(mode);
    try {
      const result = await run(
        `/resellers/${shopId}/billing-topup`,
        { amount, mode, note: note.trim(), nonce },
        { ask: { title: "تأیید تنظیم کیف پول", text: CONFIRM_TEXT, confirmLabel: "اعمال", tone: mode === "debit" ? "warning" : "accent" } },
      );
      if (result?.ok) {
        setAmount("");
        setNote("");
      }
      onSettled(result);
    } finally {
      setPending(null);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <MoneyInput label="مبلغ (تومان)" value={amount} onChange={setAmount} placeholder="مثلاً ۵۰٬۰۰۰" help={`حداقل ${toman(MIN_AMOUNT)}`} />
      <TextInput label="یادداشت" value={note} onChange={setNote} maxLength={NOTE_MAX} placeholder="اختیاری" />
      <div role="group" aria-label="نوع تنظیم کیف پول" className="grid grid-cols-2 gap-3">
        <Button variant="outline" className="!h-12 !rounded-lg" isPending={pending === "debit"} isDisabled={pending !== null || !valid} onPress={() => void submit("debit")}>
          <span aria-hidden className="size-2.5 rounded-full bg-[var(--tile-red)]" />
          کاهش
        </Button>
        <Button variant="outline" className="!h-12 !rounded-lg" isPending={pending === "credit"} isDisabled={pending !== null || !valid} onPress={() => void submit("credit")}>
          <span aria-hidden className="size-2.5 rounded-full bg-[var(--tile-green)]" />
          افزایش
        </Button>
      </div>
    </div>
  );
}

/** A shop's wallet: the balance and one adjust form. */
export function ResellerWalletSection({ shopId, balance, nonce, onSettled }: { shopId: number; balance: number; nonce: string; onSettled: (result: ActionResult | null) => void }) {
  return (
    <GlassSection title="کیف پول" description={`موجودی فعلی: ${toman(balance)} — مبلغ را وارد کنید، سپس افزایش یا کاهش را بزنید. موجودی منفی مجاز نیست.`}>
      <WalletForm shopId={shopId} nonce={nonce} onSettled={onSettled} />
    </GlassSection>
  );
}
