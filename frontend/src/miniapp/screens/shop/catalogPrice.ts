/**
 * Customer price display for temporary offers and permanent repricing — the TypeScript port of
 * the former plain-JS Mini App's catalog_price.js (renderPrice). Money is an integer; nothing here does float math.
 * When an offer ends is not shown to customers.
 */

export type PriceQuote = {
  price: number;
  original_price?: number | null;
};

export type PriceView = {
  /** What the customer pays now. */
  price: number;
  /** The struck-through earlier price, only when it is really higher. */
  previous: number | null;
};

export function priceView(quote: PriceQuote): PriceView {
  const price = Number(quote.price) || 0;
  const previous = Number(quote.original_price);
  const hasOffer = quote.original_price != null && Number.isFinite(previous) && previous > price;
  return { price, previous: hasOffer ? previous : null };
}

/** True while the plan sells below its earlier price. */
export function hasOffer(quote: PriceQuote): boolean {
  return priceView(quote).previous !== null;
}
