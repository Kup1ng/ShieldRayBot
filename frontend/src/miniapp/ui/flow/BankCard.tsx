"use client";

import { Button, Tooltip } from "@heroui/react";
import { useId } from "react";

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
    <svg aria-hidden viewBox="0 0 24 24" className="size-6 text-white/90" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round">
      {CONTACTLESS_RADII.map((radius) => (
        <path key={radius} d={contactlessArc(radius)} />
      ))}
    </svg>
  );
}

/** The gold contact chip, drawn: a rounded plate with its contact lines. */
function CardChip() {
  const gold = `chip-${useId().replace(/:/g, "")}`;
  return (
    <svg aria-hidden viewBox="0 0 36 28" className="h-7 w-9">
      <defs>
        <linearGradient id={gold} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="var(--bank-chip-light)" />
          <stop offset="55%" stopColor="var(--bank-chip-dark)" />
          <stop offset="100%" stopColor="var(--bank-chip-light)" />
        </linearGradient>
      </defs>
      <rect x="0.5" y="0.5" width="35" height="27" rx="6" fill={`url(#${gold})`} stroke="var(--bank-chip-line)" />
      <path d="M0.5 9.5H11M0.5 18.5H11M25 9.5H35.5M25 18.5H35.5M11 4V24M25 4V24M11 14H25" fill="none" stroke="var(--bank-chip-line)" strokeWidth={1} />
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
 * The destination card, full width: bank, chip and contactless mark; the number in the middle of the card
 * with its copy button beside it; the holder. The amount to pay sits in a band attached under the card,
 * which starts one corner radius behind it so the card's lower corners curve over the band (DESIGN.md,
 * «A card with an attached band»). The card's light, pattern and edge are `.bank-card` in globals.css.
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
      <div className="bank-card relative z-[1] flex aspect-[1.75] w-full flex-col justify-between overflow-hidden rounded-xl p-5 text-white">
        <span aria-hidden className="bank-card__sheen pointer-events-none absolute inset-0" />
        <div className="relative flex items-start justify-between gap-3">
          <span className="truncate text-base font-bold">{bank || "کارت به کارت"}</span>
          <span className="flex shrink-0 items-center gap-2">
            <CardChip />
            <ContactlessMark />
          </span>
        </div>
        {/* Three columns, so the copy button never pushes the number off the card's centre. */}
        <div dir="ltr" className="relative grid grid-cols-[1fr_auto_1fr] items-center gap-1">
          <span aria-hidden />
          <span className="bank-card__number num font-semibold tracking-wide whitespace-nowrap">{cardGroups(number)}</span>
          <Tooltip delay={600}>
            <Button
              isIconOnly
              size="sm"
              variant="ghost"
              aria-label="کپی شمارهٔ کارت"
              className="!size-7 !min-w-7 justify-self-start text-white hover:!bg-white/15"
              onPress={() => void onCopy()}
            >
              <CopyGlyph copied={copied} icon="solar:copy-linear" size={18} />
            </Button>
            <Tooltip.Content>
              <p>{copied ? "کپی شد" : "کپی شمارهٔ کارت"}</p>
            </Tooltip.Content>
          </Tooltip>
        </div>
        <div className="relative flex min-w-0 flex-col gap-0.5">
          <span className="text-xs text-white/70">صاحب کارت</span>
          <span className="truncate text-base font-medium">{holder || "—"}</span>
        </div>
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
