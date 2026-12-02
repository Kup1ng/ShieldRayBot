import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { COPIED_MS, CopyButton, CopyTextButton } from "./CopyFeedback";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
});

function clipboard(ok: boolean) {
  const writeText = vi.fn(async () => {
    if (!ok) throw new Error("denied");
  });
  Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
  return writeText;
}

const flush = () => act(async () => void (await Promise.resolve()));

describe("copy feedback", () => {
  it("turns the copy icon into the green check for a moment, then back", async () => {
    vi.useFakeTimers();
    const writeText = clipboard(true);
    render(<CopyButton value="abc" label="کپی کد" />);
    const button = screen.getByRole("button", { name: "کپی کد" });
    fireEvent.click(button);
    await flush();
    expect(writeText).toHaveBeenCalledWith("abc");
    expect(button.querySelector("[data-copied]")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toBe("کپی شد");
    act(() => vi.advanceTimersByTime(COPIED_MS));
    expect(button.querySelector("[data-copied]")).toBeNull();
    expect(screen.getByRole("status").textContent).toBe("");
  });

  it("a labelled button reads «کپی شد» while the check shows", async () => {
    clipboard(true);
    render(<CopyTextButton value="https://t.me/x">کپی لینک</CopyTextButton>);
    fireEvent.click(screen.getByRole("button"));
    await flush();
    expect(screen.getByRole("button").textContent).toContain("کپی شد");
  });

  it("shows no check and reports the failure when the clipboard refuses", async () => {
    clipboard(false);
    // The fallback path (execCommand) is not available in the test DOM either.
    document.execCommand = vi.fn(() => false);
    const onFail = vi.fn();
    render(<CopyButton value="abc" label="کپی کد" onFail={onFail} />);
    fireEvent.click(screen.getByRole("button", { name: "کپی کد" }));
    await flush();
    await flush();
    expect(onFail).toHaveBeenCalledOnce();
    expect(screen.getByRole("button", { name: "کپی کد" }).querySelector("[data-copied]")).toBeNull();
  });
});
