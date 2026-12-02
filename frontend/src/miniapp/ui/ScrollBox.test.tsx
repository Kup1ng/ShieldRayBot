import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { ScrollBox } from "./ScrollBox";

afterEach(() => cleanup());

describe("ScrollBox", () => {
  it("scrolls its own content with the browser's bar hidden", () => {
    const { container, getByText } = render(<ScrollBox>rows</ScrollBox>);
    const area = container.querySelector(".scroll-box") as HTMLElement;
    expect(area.className).toContain("overflow-y-auto");
    expect(area.contains(getByText("rows"))).toBe(true);
  });

  it("draws no rail while the content fits", () => {
    const { container } = render(<ScrollBox>short</ScrollBox>);
    expect(container.querySelector("[aria-hidden][hidden]")).toBeTruthy();
  });
});
