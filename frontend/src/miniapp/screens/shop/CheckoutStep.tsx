"use client";

import { Button, Input } from "@heroui/react";
import { useState } from "react";

import { LatinTextField } from "@/components/ui/DigitFields";
import { ScreenTitle } from "@/components/ui/ScreenTitle";
import { Icon } from "@/icons/Icon";

import { money } from "../../core/format";
import { ActionButton } from "../../ui/ActionButton";
import { InvoiceCard, type InvoiceLine } from "../../ui/flow/InvoiceCard";
import { StepFooter } from "../../ui/flow/StepFooter";
import { priceView } from "./catalogPrice";
import type { OrderChoice } from "./orderPay";
import { PayPicker, usePayMethods, usePayPicker } from "./PayPicker";
import { durationLabel, volumeLabel } from "./planGroups";
import { ServiceNameField } from "./ServiceNameField";
import type { Checkout, Plan } from "./types";

const CODE_MAX = 64;

type CheckoutStepProps = {
  plan: Plan;
  checkout: Checkout | null;
  wallet: number;
  /** The catalog says the shop takes wallet payment. */
  walletEnabled: boolean;
  /** The shop opened discount/gift codes and wallet top-up. */
  allowCode: boolean;
  allowTopup: boolean;
  applying: boolean;
  cancelling: boolean;
  paying: boolean;
  onApplyCode: (code: string) => void;
  onCancelCode: () => void;
  onPayWallet: () => void;
  onPayOrder: (choice: OrderChoice) => void;
  onBack: () => void;
  onTopup: () => void;
  /** The chosen way to pay, kept by the flow so going back from the payment page keeps it. */
  picked: string | null;
  onPicked: (id: string) => void;
  /** The service name the buyer may choose (required where the shop asks for one): the field's state. */
  name: { required: boolean; value: string; onChange: (value: string) => void; showProblem: boolean; attempts: number; serverProblem: string };
  /** Shop staff with free checkout may take the order free (a plain order, not a discounted one). */
  onPayFree: (() => void) | null;
};

/** The lines of «فاکتور نهایی»: what is bought, and the code when one was applied. */
function invoiceLines(plan: Plan, checkout: Checkout | null): InvoiceLine[] {
  const lines: InvoiceLine[] = [
    { label: "نوع", value: plan.name },
    { label: "زمان", value: durationLabel(plan.days) },
    { label: "حجم", value: volumeLabel(plan.gb) },
  ];
  if (checkout) lines.push({ label: "مبلغ تخفیف", value: <bdi>{money(checkout.discount)}</bdi> });
  return lines;
}

/** Figma "New service" step 2: the service name, the blue invoice with the discount code, and how to pay. */
export function CheckoutStep(props: CheckoutStepProps) {
  const { plan, checkout, wallet, allowCode, allowTopup, applying, cancelling, paying } = props;
  const view = priceView(plan);
  const payable = checkout ? checkout.amount : view.price;
  const { state: methods, reload: reloadMethods } = usePayMethods();
  const picker = usePayPicker({ methods, walletEnabled: props.walletEnabled, wallet, payable, walletOnly: plan.is_trial, picked: props.picked, onPicked: props.onPicked });
  const { pick, enough } = picker;

  const pay = () => {
    if (pick?.kind === "wallet") props.onPayWallet();
    else if (pick?.kind === "order") props.onPayOrder(pick.choice);
  };

  return (
    <>
      <ScreenTitle title="خرید سرویس" />

      {props.name.required || !plan.is_trial ? (
        <ServiceNameField
          value={props.name.value}
          onChange={props.name.onChange}
          required={props.name.required}
          showProblem={props.name.showProblem}
          attempts={props.name.attempts}
          serverProblem={props.name.serverProblem}
        />
      ) : null}

      <InvoiceCard
        lines={invoiceLines(plan, checkout)}
        amount={payable}
        originalAmount={checkout ? checkout.original_amount : view.previous}
        footer={
          plan.is_trial || !allowCode ? null : checkout ? (
            <AppliedCode code={checkout.code} cancelling={cancelling} onCancel={props.onCancelCode} />
          ) : (
            <DiscountForm applying={applying} onApply={props.onApplyCode} />
          )
        }
      />

      <PayPicker picker={picker} allowTopup={allowTopup} onTopup={props.onTopup} onRetry={() => reloadMethods()} />

      <StepFooter
        secondaryLabel="قبلی"
        onSecondary={props.onBack}
        secondaryDisabled={paying}
        primaryLabel={plan.is_trial ? "دریافت سرویس تست" : "پرداخت"}
        onPrimary={pay}
        primaryDisabled={!pick || (pick.kind === "wallet" && !enough)}
        primaryPending={paying}
      />
      {props.onPayFree && !plan.is_trial && !checkout ? (
        <ActionButton tone="neutral" icon="solar:gift-linear" fullWidth isDisabled={paying} onPress={props.onPayFree}>
          دریافت رایگان (مدیر)
        </ActionButton>
      ) : null}
    </>
  );
}

// Inside the blue invoice: the field is a white well like the price box, the button a glass one.
const CODE_INPUT =
  "!h-10 !rounded-lg !border-transparent !bg-white !text-[var(--eclipse)] placeholder:!text-[var(--eclipse)]/45 dark:!bg-[var(--eclipse)] dark:!text-white dark:placeholder:!text-white/45";
const ON_BLUE_BUTTON = "!h-10 !rounded-lg !border-transparent !bg-white/18 !text-white hover:!bg-white/25";

/**
 * The discount code row at the bottom of the invoice. The empty field follows the page, so «کد تخفیف»
 * sits at the start (right); a typed code goes left-to-right.
 */
function DiscountForm({ applying, onApply }: { applying: boolean; onApply: (code: string) => void }) {
  const [code, setCode] = useState("");
  return (
    <form
      className="flex items-center gap-2 border-t border-white/20 pt-4"
      onSubmit={(event) => {
        event.preventDefault();
        onApply(code.trim());
      }}
    >
      <LatinTextField aria-label="کد تخفیف" className="min-w-0 flex-1" value={code} onChange={setCode} maxLength={CODE_MAX}>
        <Input placeholder="کد تخفیف" dir={code ? "ltr" : "rtl"} autoComplete="off" autoCapitalize="characters" spellCheck={false} className={CODE_INPUT} />
      </LatinTextField>
      <Button type="submit" isPending={applying} className={ON_BLUE_BUTTON}>
        اعمال
      </Button>
    </form>
  );
}

/** The applied code on the invoice, with the way back to the full price. */
function AppliedCode({ code, cancelling, onCancel }: { code: string; cancelling: boolean; onCancel: () => void }) {
  return (
    <div className="flex items-center justify-between gap-3 border-t border-white/20 pt-4">
      <span className="flex min-w-0 items-center gap-2 text-sm font-medium">
        <Icon name="solar:ticket-sale-bold" size={20} className="shrink-0" />
        <span className="text-white/80">کد تخفیف:</span>
        <bdi className="ltr truncate">{code}</bdi>
      </span>
      <Button size="sm" isPending={cancelling} onPress={onCancel} className={`${ON_BLUE_BUTTON} !h-9`}>
        حذف کد و انصراف
      </Button>
    </div>
  );
}
