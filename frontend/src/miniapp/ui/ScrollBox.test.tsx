import { act, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ScrollBox } from "./ScrollBox";

type Observed = { callback: IntersectionObserverCallback; options?: IntersectionObserverInit; disconnect: ReturnType<typeof vi.fn> };

function fakeIntersections(): Observed[] {
  const made: Observed[] = [];
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      disconnect = vi.fn();
      constructor(callback: IntersectionObserverCallback, options?: IntersectionObserverInit) {
        made.push({ callback, options, disconnect: this.disconnect });
      }
      observe() {}
    },
  );
  return made;
}

const seeEnd = (observed: Observed) =>
  act(() => observed.callback([{ isIntersecting: true } as IntersectionObserverEntry], {} as IntersectionObserver));

describe("ScrollBox", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("asks for more when the end comes near, inside its own box", () => {
    const made = fakeIntersections();
    const onNearEnd = vi.fn();
    const { container } = render(<ScrollBox onNearEnd={onNearEnd}>rows</ScrollBox>);
    expect(made).toHaveLength(1);
    expect(made[0].options?.root).toBe(container.querySelector(".scroll-box"));
    seeEnd(made[0]);
    expect(onNearEnd).toHaveBeenCalledTimes(1);
  });

  it("watches nothing while there is nothing more to load, and starts again when there is", () => {
    const made = fakeIntersections();
    const onNearEnd = vi.fn();
    const { rerender } = render(<ScrollBox>rows</ScrollBox>);
    expect(made).toHaveLength(0);
    rerender(<ScrollBox onNearEnd={onNearEnd}>rows</ScrollBox>);
    expect(made).toHaveLength(1);
    rerender(<ScrollBox>rows</ScrollBox>);
    expect(made[0].disconnect).toHaveBeenCalled();
  });

  it("hides the browser's bar and draws no rail while the content fits", () => {
    fakeIntersections();
    const { container } = render(<ScrollBox>short</ScrollBox>);
    expect(container.querySelector(".scroll-box")).toBeTruthy();
    const rail = container.querySelector("[aria-hidden][hidden]");
    expect(rail).toBeTruthy();
  });
});
