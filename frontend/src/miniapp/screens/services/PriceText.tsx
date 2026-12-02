import { money } from "../../core/format";
import { priceView } from "../shop/catalogPrice";
import { PriceArrow } from "../shop/PriceText";
import type { Quote } from "./types";

/** A price; while an offer runs, the earlier price struck through. */
export function PriceText({ quote, className = "" }: { quote: Quote; className?: string }) {
  const view = priceView(quote);
  return (
    <span className={`inline-flex flex-col items-end ${className}`}>
      <span className="inline-flex items-center gap-1.5">
        {view.previous !== null ? (
          <>
            <s className="text-xs font-normal text-muted">
              <bdi>{money(view.previous)}</bdi>
            </s>
            <PriceArrow />
          </>
        ) : null}
        <b className="font-semibold">
          <bdi>{money(view.price)}</bdi>
        </b>
      </span>
    </span>
  );
}
