import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { GuideSlides, GuideVideos } from "./GuideMediaViews";
import type { GuideStep } from "./guideMedia";

afterEach(cleanup);

const HOSTILE = "<img src=x onerror=alert(1)>";
const STEPS: GuideStep[] = [
  { id: "a1", src: "https://panel.test/api/mini/guide-media/1", caption: "برنامه را باز کنید" },
  { id: "a2", src: "https://panel.test/api/mini/guide-media/2", caption: HOSTILE },
  { id: "a3", src: "https://panel.test/api/mini/guide-media/3", caption: "" },
];

const counter = () => screen.getByText(/^مرحلهٔ .+ از .+$/).textContent;
const images = () => Array.from(document.querySelectorAll("img"));
const frame = () => screen.getByRole("group");

describe("guide step slideshow", () => {
  it("moves between steps with the buttons and never past the first or last step", async () => {
    const user = userEvent.setup();
    render(<GuideSlides steps={STEPS} />);
    expect(counter()).toBe("مرحلهٔ ۱ از ۳");
    expect(screen.getByText("برنامه را باز کنید")).toBeTruthy();
    const back = screen.getByRole("button", { name: "مرحلهٔ قبل" });
    const next = screen.getByRole("button", { name: "مرحلهٔ بعد" });
    expect(back.hasAttribute("disabled") || back.getAttribute("aria-disabled") === "true").toBe(true);

    await user.click(next);
    expect(counter()).toBe("مرحلهٔ ۲ از ۳");
    expect(screen.getByText(HOSTILE)).toBeTruthy();
    expect(document.querySelector("img[onerror]")).toBeNull();

    await user.click(next);
    expect(counter()).toBe("مرحلهٔ ۳ از ۳");
    expect(screen.queryByText("برنامه را باز کنید")).toBeNull();
    expect(next.hasAttribute("disabled") || next.getAttribute("aria-disabled") === "true").toBe(true);
    await user.click(back);
    expect(counter()).toBe("مرحلهٔ ۲ از ۳");
  });

  it("keeps back, next and the counter on the picture itself, so they are in view whenever the picture is", () => {
    render(<GuideSlides steps={STEPS} />);
    for (const name of ["مرحلهٔ قبل", "مرحلهٔ بعد"]) expect(frame().contains(screen.getByRole("button", { name }))).toBe(true);
    expect(frame().contains(screen.getByText(/^مرحلهٔ .+ از .+$/))).toBe(true);
  });

  it("follows the arrow keys in reading order, and Home and End", () => {
    render(<GuideSlides steps={STEPS} />);
    fireEvent.keyDown(frame(), { key: "ArrowLeft" });
    expect(counter()).toBe("مرحلهٔ ۲ از ۳");
    fireEvent.keyDown(frame(), { key: "End" });
    expect(counter()).toBe("مرحلهٔ ۳ از ۳");
    fireEvent.keyDown(frame(), { key: "ArrowLeft" });
    expect(counter()).toBe("مرحلهٔ ۳ از ۳");
    fireEvent.keyDown(frame(), { key: "ArrowRight" });
    expect(counter()).toBe("مرحلهٔ ۲ از ۳");
    fireEvent.keyDown(frame(), { key: "Home" });
    expect(counter()).toBe("مرحلهٔ ۱ از ۳");
    expect(frame().getAttribute("aria-label")).toBe("مرحلهٔ ۱ از ۳");
  });

  it("changes step on a horizontal swipe only", () => {
    render(<GuideSlides steps={STEPS} />);
    fireEvent.pointerDown(frame(), { clientX: 100, clientY: 100 });
    fireEvent.pointerUp(frame(), { clientX: 105, clientY: 200 });
    expect(counter()).toBe("مرحلهٔ ۱ از ۳");
    fireEvent.pointerDown(frame(), { clientX: 100, clientY: 100 });
    fireEvent.pointerUp(frame(), { clientX: 200, clientY: 104 });
    expect(counter()).toBe("مرحلهٔ ۲ از ۳");
  });

  it("loads a step when the reader gets near it, shows its loading and error states, and retries", async () => {
    const user = userEvent.setup();
    render(<GuideSlides steps={STEPS} />);
    expect(images().map((img) => img.getAttribute("src"))).toEqual([STEPS[0].src, STEPS[1].src]);
    expect(screen.getByRole("status").textContent).toContain("در حال بارگذاری");

    fireEvent.load(images()[0]);
    expect(screen.queryByRole("status")).toBeNull();

    fireEvent.keyDown(frame(), { key: "ArrowLeft" });
    expect(images()).toHaveLength(3);
    fireEvent.error(images()[1]);
    expect(screen.getByRole("alert").textContent).toContain("تصویر این مرحله بارگذاری نشد.");
    const failed = images()[1];

    await user.click(screen.getByRole("button", { name: /تلاش دوباره/ }));
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByRole("status")).toBeTruthy();
    expect(images()[1]).not.toBe(failed);
  });
});

describe("guide videos", () => {
  it("plays each video in place with its title, and offers a retry when it fails", async () => {
    const user = userEvent.setup();
    render(<GuideVideos videos={[{ id: "v1", src: "https://panel.test/v1", title: HOSTILE }, { id: "v2", src: "https://panel.test/v2", title: "" }]} />);
    const players = Array.from(document.querySelectorAll("video"));
    expect(players.map((v) => [v.getAttribute("src"), v.hasAttribute("controls"), v.hasAttribute("playsinline"), v.getAttribute("preload")])).toEqual([
      // «#t=0.1» shows the first frame before play instead of a black box.
      ["https://panel.test/v1#t=0.1", true, true, "metadata"],
      ["https://panel.test/v2#t=0.1", true, true, "metadata"],
    ]);
    expect(screen.getByText(HOSTILE)).toBeTruthy();
    expect(players[1].getAttribute("aria-label")).toBe("ویدیوی ۲");

    fireEvent.error(players[0]);
    expect(screen.getByRole("alert").textContent).toContain("این ویدیو پخش نشد.");
    await user.click(screen.getByRole("button", { name: /تلاش دوباره/ }));
    expect(document.querySelectorAll("video")).toHaveLength(2);
  });

  it("draws nothing without videos", () => {
    const { container } = render(<GuideVideos videos={[]} />);
    expect(container.innerHTML).toBe("");
  });
});
