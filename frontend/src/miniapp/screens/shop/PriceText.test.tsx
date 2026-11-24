import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import "../../test/harness"; // unmounts rendered screens after every test
import { hasOffer, priceView, type PriceQuote } from "./catalogPrice";
import { PlanPicker } from "./PlanPicker";
import { PriceText } from "./PriceText";
import type { Plan } from "./types";

// The catalog still sends when an offer ends; the Mini App must not show it.
const OFFER = { price: 80000, original_price: 100000, discount_ends_at: "2026-10-14T12:00:00Z" } as PriceQuote;

describe("catalog price display", () => {
  it("shows a temporary offer as the struck-out old price and the new price", () => {
    const { container } = render(<PriceText quote={OFFER} />);
    const old = container.querySelector("s");
    expect(old?.textContent).toContain("۱۰۰,۰۰۰ تومان");
    expect(screen.getByText("۸۰,۰۰۰ تومان").closest("b")).toBeTruthy();
    expect(screen.getByText("۸۰,۰۰۰ تومان").closest("s")).toBeNull();
  });

  it("never shows when the offer ends", () => {
    const { container } = render(<PriceText quote={OFFER} />);
    expect(container.textContent).not.toContain("تخفیف تا");
    expect(container.textContent).not.toContain("۱۴۰۵");
  });

  it("reads the old price aloud for screen readers", () => {
    render(<PriceText quote={{ price: 80000, original_price: 100000 }} />);
    expect(screen.getByText(/قیمت پیشین/)).toBeTruthy();
  });

  it("keeps the amount in a bidi-isolated span, never a forced left-to-right box", () => {
    // Forcing LTR would put the currency before the amount inside Persian text.
    const { container } = render(<PriceText quote={OFFER} />);
    expect(container.querySelector('[dir="ltr"]')).toBeNull();
    expect(container.querySelectorAll("bdi").length).toBeGreaterThanOrEqual(2);
  });

  it("shows a permanent price plainly, with no strike-through", () => {
    const { container } = render(<PriceText quote={{ price: 80000, original_price: null }} />);
    expect(container.querySelector("s")).toBeNull();
    expect(screen.queryByText(/تخفیف/)).toBeNull();
    expect(screen.getByText("۸۰,۰۰۰ تومان")).toBeTruthy();
  });

  it("does not strike anything out when the old price is not higher", () => {
    const { container } = render(<PriceText quote={{ price: 100000, original_price: 80000 }} />);
    expect(container.querySelector("s")).toBeNull();
    expect(screen.queryByText(/تخفیف/)).toBeNull();
  });

  it("the shop footer shows only the price to pay of a discounted plan, never the struck old price", () => {
    const plan = { id: 1, name: "ماهانه", days: 30, gb: 50, is_trial: false, ...OFFER } as Plan;
    render(<PlanPicker plans={[plan]} plan={plan} onSelect={() => undefined} onNext={() => undefined} />);
    const footer = screen.getByText("قیمت:", { exact: false }).parentElement as HTMLElement;
    expect(footer.querySelector("s")).toBeNull();
    expect(footer.textContent).toContain("۸۰,۰۰۰ تومان");
    expect(footer.textContent).not.toContain("۱۰۰,۰۰۰");
  });

  it("turns hostile price values into plain numbers and no markup", () => {
    const hostile = { price: '<img onerror="alert(1)">', original_price: 100, discount_ends_at: '<svg onload="alert(1)">' } as unknown as PriceQuote;
    const { container } = render(<PriceText quote={hostile} />);
    // The arrow between the prices is the only (icon) svg; nothing from the values becomes an element.
    expect(container.querySelector("img, svg[onload]")).toBeNull();
    expect(container.innerHTML).not.toContain("onerror");
    expect(container.innerHTML).not.toContain("onload");
  });
});

describe("priceView", () => {
  it("is plain when there is no real offer", () => {
    expect(priceView({ price: 80, original_price: null })).toEqual({ price: 80, previous: null });
    expect(priceView({ price: 100, original_price: 80 })).toEqual({ price: 100, previous: null });
    expect(priceView({ price: 100, original_price: 100 }).previous).toBeNull();
  });

  it("keeps whole-number money", () => {
    expect(priceView(OFFER)).toEqual({ price: 80000, previous: 100000 });
  });

  it("tells a discounted plan from a full-price one", () => {
    expect(hasOffer(OFFER)).toBe(true);
    expect(hasOffer({ price: 80000, original_price: null })).toBe(false);
    expect(hasOffer({ price: 100000, original_price: 80000 })).toBe(false);
  });
});
