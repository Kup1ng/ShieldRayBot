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
    <svg aria-hidden viewBox="0 0 24 24" className="size-6 text-white/90" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round">
      {CONTACTLESS_RADII.map((radius) => (
        <path key={radius} d={contactlessArc(radius)} />
      ))}
    </svg>
  );
}

/**
 * The card's cascading bands: translucent circles far larger than the card, overlapping from the top
 * corner and the bottom corner, so their edges cross it as soft curves (colours in globals.css).
 */
function CardBands() {
  return (
    <svg aria-hidden viewBox="0 0 350 200" preserveAspectRatio="xMidYMid slice" className="pointer-events-none absolute inset-0 size-full">
      <circle cx="300" cy="-70" r="240" fill="var(--bank-card-band-faint)" />
      <circle cx="330" cy="-40" r="175" fill="var(--bank-card-band-light)" />
      <circle cx="350" cy="-20" r="110" fill="var(--bank-card-band-faint)" />
      <circle cx="40" cy="290" r="200" fill="var(--bank-card-band-deep)" />
      <circle cx="-20" cy="250" r="130" fill="var(--bank-card-band-faint)" />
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
 * The destination card, full width: bank and contactless mark; the number large in the middle of the card;
 * the holder, with the copy button opposite. The amount to pay sits in a band attached under the card,
 * which starts one corner radius behind it so the card's lower corners curve over the band (DESIGN.md,
 * «A card with an attached band»). The card's colours and edge are `.bank-card` in globals.css.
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
        <CardBands />
        <div className="relative flex items-center justify-between gap-3">
          <span className="truncate text-base font-bold">{bank || "کارت به کارت"}</span>
          <ContactlessMark />
        </div>
        {/* The number has the card's width to itself, so it sits exactly in the middle. */}
        <p dir="ltr" className="bank-card__number num relative text-center font-semibold tracking-wide whitespace-nowrap">
          {cardGroups(number)}
        </p>
        <div className="relative flex items-center justify-between gap-3">
          <span className="min-w-0 truncate text-base font-medium">{holder || ""}</span>
          <Tooltip delay={600}>
            <Button
              isIconOnly
              size="sm"
              variant="ghost"
              aria-label="کپی شمارهٔ کارت"
              className="!size-9 !min-w-9 shrink-0 text-white hover:!bg-white/15"
              onPress={() => void onCopy()}
            >
              <CopyGlyph copied={copied} icon="solar:copy-linear" size={20} />
            </Button>
            <Tooltip.Content>
              <p>{copied ? "کپی شد" : "کپی شمارهٔ کارت"}</p>
            </Tooltip.Content>
          </Tooltip>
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
