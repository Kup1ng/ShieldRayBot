import { afterEach, describe, expect, it, vi } from "vitest";

import { revealRadius, revealThemeChange, THEME_SWITCH_CLASS } from "./themeTransition";

// The DOM typings declare startViewTransition as always present; tests add and remove a fake.
type Doc = { startViewTransition?: unknown };
const doc = document as unknown as Doc;

afterEach(() => {
  delete doc.startViewTransition;
  document.documentElement.classList.remove(THEME_SWITCH_CLASS);
  vi.restoreAllMocks();
});

describe("revealRadius", () => {
  it("reaches the farthest corner of the viewport", () => {
    expect(revealRadius({ x: 0, y: 0 }, 300, 400)).toBe(500);
    expect(revealRadius({ x: 300, y: 400 }, 300, 400)).toBe(500);
    expect(revealRadius({ x: 150, y: 200 }, 300, 400)).toBe(250);
  });
});

describe("revealThemeChange", () => {
  it("switches at once when the browser has no view transitions", () => {
    const update = vi.fn();
    revealThemeChange(update, { x: 10, y: 10 });
    expect(update).toHaveBeenCalledOnce();
    expect(document.documentElement.classList.contains(THEME_SWITCH_CLASS)).toBe(false);
  });

  it("switches at once without an origin", () => {
    const start = vi.fn();
    doc.startViewTransition = start;
    const update = vi.fn();
    revealThemeChange(update, null);
    expect(update).toHaveBeenCalledOnce();
    expect(start).not.toHaveBeenCalled();
  });

  it("reveals the new theme as a circle from the origin, then cleans up", async () => {
    let finish: () => void = () => undefined;
    const finished = new Promise<void>((resolve) => (finish = resolve));
    doc.startViewTransition = (update: () => void) => {
      update();
      return { ready: Promise.resolve(), finished };
    };
    const animate = vi.fn();
    document.documentElement.animate = animate as unknown as typeof document.documentElement.animate;
    const update = vi.fn();

    revealThemeChange(update, { x: 20, y: 30 });
    expect(update).toHaveBeenCalledOnce();
    expect(document.documentElement.classList.contains(THEME_SWITCH_CLASS)).toBe(true);

    await Promise.resolve();
    await Promise.resolve();
    expect(animate).toHaveBeenCalledOnce();
    const [frames, options] = animate.mock.calls[0];
    expect(frames.clipPath[0]).toBe("circle(0px at 20px 30px)");
    expect(options.pseudoElement).toBe("::view-transition-new(root)");

    finish();
    await finished;
    await Promise.resolve();
    await Promise.resolve();
    expect(document.documentElement.classList.contains(THEME_SWITCH_CLASS)).toBe(false);
  });
});
