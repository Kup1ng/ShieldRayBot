import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { InfoRow } from "./InfoRow";

/** jsdom has no layout: give the text box and the action the widths a 375px phone would. */
function layout({ room, text }: { room: number; text: number }) {
  const saved: [object, string, PropertyDescriptor | undefined][] = [];
  const define = (proto: object, key: string, get: (this: HTMLElement) => number) => {
    saved.push([proto, key, Object.getOwnPropertyDescriptor(proto, key)]);
    Object.defineProperty(proto, key, { configurable: true, get });
  };
  define(HTMLElement.prototype, "clientWidth", function () {
    // The box's room grows by what the action gives up when it shrinks to its icon.
    const action = this.parentElement?.lastElementChild as HTMLElement | null;
    return this.tagName === "P" ? room + (action?.textContent?.includes("افزایش") ? 0 : 44) : 0;
  });
  define(HTMLElement.prototype, "scrollWidth", function () {
    return this.tagName === "P" && this.style.whiteSpace === "nowrap" ? text : 0;
  });
  define(HTMLElement.prototype, "offsetWidth", function () {
    return this.textContent?.includes("افزایش") ? 78 : 34;
  });
  // Put back jsdom's own getters (offsetWidth is HTMLElement's; the others are Element's).
  return () =>
    saved.reverse().forEach(([proto, key, original]) => {
      if (original) Object.defineProperty(proto, key, original);
      else delete (proto as Record<string, unknown>)[key];
    });
}

let undo: () => void = () => undefined;
afterEach(() => {
  cleanup();
  undo();
});

const row = () => (
  <InfoRow
    icon="solar:wallet-bold"
    label="موجودی"
    value="۲۴۰,۰۰۰ تومان"
    action={<button type="button">افزایش</button>}
    compactAction={<button type="button" aria-label="افزایش موجودی" />}
  />
);

describe("info row with a compact action", () => {
  it("keeps the worded action while «label: value» fits beside it", () => {
    undo = layout({ room: 141, text: 120 });
    render(row());
    expect(screen.getByRole("button").textContent).toBe("افزایش");
  });

  it("gives way to the icon alone once the text would touch it, and keeps the text on one line", () => {
    undo = layout({ room: 141, text: 158 });
    render(row());
    expect(screen.getByRole("button", { name: "افزایش موجودی" }).textContent).toBe("");
    expect(screen.getByText("۲۴۰,۰۰۰ تومان")).toBeTruthy();
  });

  it("measures without leaving the text unwrapped", () => {
    undo = layout({ room: 141, text: 158 });
    const { container } = render(row());
    expect((container.querySelector("p") as HTMLElement).style.whiteSpace).toBe("");
  });
});
