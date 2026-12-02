import { renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useStepScroll } from "./useStepScroll";

describe("step scroll", () => {
  afterEach(() => vi.restoreAllMocks());

  it("opens every new step at the top of the page, and leaves the page alone while the step stays", () => {
    const scroll = vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
    const { rerender } = renderHook(({ step }) => useStepScroll(step), { initialProps: { step: "pick" } });
    expect(scroll).toHaveBeenCalledTimes(1);
    rerender({ step: "pick" });
    expect(scroll).toHaveBeenCalledTimes(1);
    rerender({ step: "invoice" });
    expect(scroll).toHaveBeenCalledTimes(2);
    expect(scroll).toHaveBeenLastCalledWith(0, 0);
  });
});
