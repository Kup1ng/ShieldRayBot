"use client";

import { Button, Tooltip } from "@heroui/react";

import { CopyGlyph, useCopyFeedback } from "@/components/ui/CopyFeedback";

import { money } from "../../core/format";
import { useMini } from "../../state/store";

const CARD_GROUP = 4;

/** «5047 0611 3715 3751» for a card number; anything else is shown as given. */
export function cardGroups(number: string): string {
  const digits = number.replace(/[\s-]+/g, "");
  if (!/^\d{12,19}$/.test(digits)) return number;
  const parts: string[] = [];
  for (let i = 0; i < digits.length; i += CARD_GROUP) parts.push(digits.slice(i, i + CARD_GROUP));
  return parts.join(" ");
}

// The contactless mark of a bank card: four arcs widening to the left, as on the cards themselves.
const CONTACTLESS_CENTER = { x: 20, y: 12 };
const CONTACTLESS_RADII = [3.5, 7, 10.5, 14];
const CONTACTLESS_SPREAD = (50 * Math.PI) / 180;

function contactlessArc(radius: number): string {
  const x = CONTACTLESS_CENTER.x - radius * Math.cos(CONTACTLESS_SPREAD);
  const dy = radius * Math.sin(CONTACTLESS_SPREAD);
  return `M ${x.toFixed(2)} ${(CONTACTLESS_CENTER.y - dy).toFixed(2)} A ${radius} ${radius} 0 0 0 ${x.toFixed(2)} ${(CONTACTLESS_CENTER.y + dy).toFixed(2)}`;
}

function ContactlessMark() {
  return (
    <svg aria-hidden viewBox="0 0 24 24" className="size-7 text-white" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round">
      {CONTACTLESS_RADII.map((radius) => (
        <path key={radius} d={contactlessArc(radius)} />
      ))}
    </svg>
  );
}

type BankCardProps = {
  number: string;
  holder?: string | null;
  bank?: string | null;
  /** «لطفاً مبلغ … را واریز نمایید» under the card. */
  amount: number;
};

/**
 * The destination card, full width: bank and contactless mark, the number with copy, the holder. The
 * amount to pay sits in a band attached under the card, which starts one corner radius behind it so the
 * card's lower corners curve over the band (DESIGN.md, «A card with an attached band»).
 */
export function BankCard({ number, holder, bank, amount }: BankCardProps) {
  const { notify } = useMini();
  const digits = number.replace(/[\s-]+/g, "");
  const { copied, copy } = useCopyFeedback();
  const onCopy = async () => {
    if (!(await copy(digits))) notify("کپی انجام نشد", "err");
  };
  return (
    <section aria-label="کارت مقصد" className="flex flex-col">
      <div className="relative z-[1] flex aspect-[1.85] w-full flex-col justify-between overflow-hidden rounded-xl bg-gradient-to-br from-[oklch(62%_0.22_305)] via-[oklch(50%_0.24_300)] to-[oklch(38%_0.2_290)] p-5 text-white shadow-[0_18px_36px_-12px_rgb(120_40_200/0.55)]">
        <span aria-hidden className="absolute -end-12 -top-20 size-56 rounded-full bg-white/8" />
        <div className="relative flex items-center justify-between">
          <span className="text-sm font-bold text-white">{bank || "کارت به کارت"}</span>
          <ContactlessMark />
        </div>
        <div dir="ltr" className="relative flex items-center justify-end gap-2">
          <span className="num text-lg font-semibold tracking-wider">{cardGroups(number)}</span>
          <Tooltip delay={600}>
            <Button isIconOnly size="sm" variant="ghost" aria-label="کپی شمارهٔ کارت" className="!size-8 !min-w-8 text-white hover:!bg-white/15" onPress={() => void onCopy()}>
              <CopyGlyph copied={copied} icon="solar:copy-linear" size={20} />
            </Button>
            <Tooltip.Content>
              <p>{copied ? "کپی شد" : "کپی شمارهٔ کارت"}</p>
            </Tooltip.Content>
          </Tooltip>
        </div>
        <span className="relative truncate text-base font-medium">{holder || ""}</span>
      </div>
      <p className="inset-tile -mt-[var(--radius-xl)] rounded-b-xl px-4 pb-3.5 pt-[calc(var(--radius-xl)+0.875rem)] text-center text-sm text-foreground">
        لطفاً مبلغ{" "}
        <b className="num text-accent">
          <bdi>{money(amount)}</bdi>
        </b>{" "}
        را واریز نمایید
      </p>
    </section>
  );
}
