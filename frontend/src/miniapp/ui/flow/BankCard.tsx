"use client";

import { Button, Tooltip } from "@heroui/react";
import { useId } from "react";

import { CopyGlyph, useCopyFeedback } from "@/components/ui/CopyFeedback";

import { money } from "../../core/format";
import { useMini } from "../../state/store";
import { bankLogo } from "./bankLogos";

const CARD_GROUP = 4;

/** «5047 0611 3715 3751» for a card number; anything else is shown as given. */
export function cardGroups(number: string): string {
  const digits = number.replace(/[\s-]+/g, "");
  if (!/^\d{12,19}$/.test(digits)) return number;
  const parts: string[] = [];
  for (let i = 0; i < digits.length; i += CARD_GROUP) parts.push(digits.slice(i, i + CARD_GROUP));
  return parts.join(" ");
}

// The contactless signal: three arcs widening to the left, as on the cards themselves.
const SIGNAL_CENTER = { x: 20, y: 12 };
const SIGNAL_RADII = [4.5, 9, 13.5];
const SIGNAL_SPREAD = (50 * Math.PI) / 180;

function signalArc(radius: number): string {
  const x = SIGNAL_CENTER.x - radius * Math.cos(SIGNAL_SPREAD);
  const dy = radius * Math.sin(SIGNAL_SPREAD);
  return `M ${x.toFixed(2)} ${(SIGNAL_CENTER.y - dy).toFixed(2)} A ${radius} ${radius} 0 0 0 ${x.toFixed(2)} ${(SIGNAL_CENTER.y + dy).toFixed(2)}`;
}

function SignalMark() {
  return (
    <svg aria-hidden viewBox="0 0 24 24" className="size-6 text-white/90" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round">
      {SIGNAL_RADII.map((radius) => (
        <path key={radius} d={signalArc(radius)} />
      ))}
    </svg>
  );
}

/**
 * The card face the Owner chose («Visa Card 3»), in our purple: a light violet corner into deep purple
 * and two soft white waves. Drawn to the card's box; the card's own rounded corners clip it.
 */
function CardFace() {
  const fade = `card-face-${useId().replace(/:/g, "")}`;
  return (
    <svg aria-hidden viewBox="0 0 335 185" preserveAspectRatio="none" className="pointer-events-none absolute inset-0 size-full">
      <defs>
        <linearGradient id={fade} x1="-48" y1="-20" x2="382" y2="205.5" gradientUnits="userSpaceOnUse">
          <stop offset="0.122" stopColor="var(--bank-card-from)" />
          <stop offset="0.879" stopColor="var(--bank-card-to)" />
        </linearGradient>
      </defs>
      <rect width="335" height="185" fill={`url(#${fade})`} />
      <path
        fill="var(--bank-card-wave)"
        fillRule="evenodd"
        d="M201.138 57.8437C187.224 90.2916 173.856 121.467 112.442 119.792C56.0893 118.255 20.3465 123.935 0 133.758V185H335V0H245.206C220.223 13.3373 210.556 35.8821 201.138 57.8437Z"
      />
      <path
        fill="var(--bank-card-wave)"
        fillRule="evenodd"
        d="M335 0V185H2.33121C-5.61423 146.551 24.4165 123.134 129.5 126C188.143 127.599 200.908 97.8309 214.194 66.847C228.563 33.3395 243.541 -1.58956 317.814 0.196319Z"
      />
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
 * The destination card, full width, in the Owner's card style: the bank's white logo and the signal at the top;
 * the holder and, under it, the number in the card's monospace face with the copy button on its right. The
 * amount to pay sits in a band attached under the card, which starts one corner radius behind it so the
 * card's lower corners curve over the band (DESIGN.md, «A card with an attached band»).
 */
export function BankCard({ number, holder, bank, amount }: BankCardProps) {
  const { notify } = useMini();
  const digits = number.replace(/[\s-]+/g, "");
  const { copied, copy } = useCopyFeedback();
  const logo = bankLogo(digits);
  const onCopy = async () => {
    if (!(await copy(digits))) notify("کپی انجام نشد", "err");
  };
  return (
    <section aria-label="کارت مقصد" className="flex flex-col">
      <div className="bank-card relative z-[1] flex aspect-[335/185] w-full flex-col justify-between overflow-hidden rounded-xl p-5 text-white">
        <CardFace />
        <div className="relative flex items-center justify-between gap-3">
          {/* The issuing bank's white logo, from the card number; a card from a bank without one names the bank. */}
          {logo ? (
            <img src={logo.src} alt={logo.name} className="size-9 shrink-0 object-contain" />
          ) : (
            <span className="min-w-0 truncate text-sm font-semibold">{bank || "کارت"}</span>
          )}
          <SignalMark />
        </div>
        {/* One grid for the holder and the number: the number sits exactly in the card's middle with the copy
            button in the space on its right (on a narrow phone the button may reach into the card's edge padding
            rather than push the number aside); the holder ends where the number ends and runs to the left. */}
        <div dir="ltr" className="relative grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-y-1">
          <span dir="rtl" className="col-span-2 col-start-1 min-w-0 truncate text-right text-base font-medium">
            {holder || ""}
          </span>
          <span aria-hidden className="col-start-1" />
          <p className="bank-card__number whitespace-nowrap">{cardGroups(number)}</p>
          <Tooltip delay={600}>
            <Button
              isIconOnly
              size="sm"
              variant="ghost"
              aria-label="کپی شمارهٔ کارت"
              className="ms-1 !size-7 !min-w-7 justify-self-start text-white hover:!bg-white/15"
              onPress={() => void onCopy()}
            >
              <CopyGlyph copied={copied} icon="solar:copy-linear" size={18} />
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
