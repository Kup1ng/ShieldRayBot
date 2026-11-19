"use client";

import { Icon } from "@/icons/Icon";

import { money } from "../../core/format";
import { priceView, type PriceQuote } from "./catalogPrice";

/** From the earlier price to the current one, read right to left. */
export function PriceArrow() {
  return <Icon name="solar:arrow-left-linear" size={12} className="shrink-0 self-center opacity-70" />;
}

/** «قبلی ← فعلی» while an offer runs, or just the price (port of catalog_price.js). */
export function PriceText({ quote, className = "" }: { quote: PriceQuote; className?: string }) {
  const view = priceView(quote);
  return (
    <span className={`inline-flex flex-col ${className}`}>
      <span className="inline-flex flex-wrap items-baseline gap-1.5">
        {view.previous !== null ? (
          <>
            <s className="num text-xs opacity-70">
              <span className="sr-only">قیمت پیشین: </span>
              <bdi>{money(view.previous)}</bdi>
            </s>
            <PriceArrow />
          </>
        ) : null}
        <b className="num font-semibold">
          <bdi>{money(view.price)}</bdi>
        </b>
      </span>
    </span>
  );
}
