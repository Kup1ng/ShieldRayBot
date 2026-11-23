import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { revealOffset, revealSelectedTabs } from "./tabScroll";

afterEach(cleanup);

describe("revealOffset", () => {
  const scroller = { left: 100, right: 400 };

  it("does not move when the tab sits inside the strip", () => {
    expect(revealOffset(scroller, { left: 150, right: 250 })).toBe(0);
  });

  it("moves toward the left edge for a tab hidden on the left", () => {
    expect(revealOffset(scroller, { left: 20, right: 90 })).toBeLessThan(0);
  });

  it("moves toward the right edge for a tab hidden on the right", () => {
    expect(revealOffset(scroller, { left: 380, right: 470 })).toBeGreaterThan(0);
  });

  it("leaves room so the neighbouring tab peeks out", () => {
    expect(revealOffset(scroller, { left: 100, right: 180 }, 10)).toBe(-10);
    expect(revealOffset(scroller, { left: 320, right: 400 }, 10)).toBe(10);
  });
});

function box(left: number, right: number): DOMRect {
  return { left, right, top: 0, bottom: 0, width: right - left, height: 0, x: left, y: 0, toJSON: () => ({}) };
}

function mountStrip(tabRect: DOMRect, scrollWidth = 600) {
  const { container } = render(
    <div className="scroll-shadow--horizontal">
      <div role="tablist">
        <div role="tab" aria-selected="true" id="selected">
          ظاهر و برند
        </div>
      </div>
    </div>,
  );
  const scroller = container.querySelector<HTMLElement>(".scroll-shadow--horizontal")!;
  const tab = container.querySelector<HTMLElement>("#selected")!;
  Object.defineProperty(scroller, "scrollWidth", { value: scrollWidth });
  Object.defineProperty(scroller, "clientWidth", { value: 300 });
  scroller.getBoundingClientRect = () => box(100, 400);
  tab.getBoundingClientRect = () => tabRect;
  return { scroller, tab };
}

describe("revealSelectedTabs", () => {
  it("scrolls the strip when the selected tab was added out of sight", () => {
    const { scroller, tab } = mountStrip(box(430, 520));
    revealSelectedTabs([{ type: "childList", target: scroller, addedNodes: [tab] as unknown as NodeList }]);
    expect(scroller.scrollLeft).toBeGreaterThan(0);
  });

  it("scrolls the strip when a tab becomes selected", () => {
    const { scroller, tab } = mountStrip(box(430, 520));
    revealSelectedTabs([{ type: "attributes", target: tab, addedNodes: [] as unknown as NodeList }]);
    expect(scroller.scrollLeft).toBeGreaterThan(0);
  });

  it("leaves a strip alone when its tab is already visible", () => {
    const { scroller, tab } = mountStrip(box(200, 300));
    revealSelectedTabs([{ type: "attributes", target: tab, addedNodes: [] as unknown as NodeList }]);
    expect(scroller.scrollLeft).toBe(0);
  });

  it("ignores a strip that does not overflow", () => {
    const { scroller, tab } = mountStrip(box(430, 520), 300);
    revealSelectedTabs([{ type: "attributes", target: tab, addedNodes: [] as unknown as NodeList }]);
    expect(scroller.scrollLeft).toBe(0);
  });
});
