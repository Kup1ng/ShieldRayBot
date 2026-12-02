import { describe, expect, it } from "vitest";

import { clampStep, guideMedia, guideMediaSrc, mediaCountText, stepForKey, stepLabel, swipeStep } from "./guideMedia";

const TOKEN = "p.1790000000.0123456789abcdef0123456789abcdef";
const PHOTO = `/api/mini/guide-media/a1b2c3d4e5f6/${TOKEN}`;
const VIDEO = `/api/mini/guide-media/b1b2c3d4e5f6/5.1790000000.0123456789abcdef0123456789abcdef`;
const ORIGIN = "https://panel.example.com";

describe("guide media links", () => {
  it("accepts only the server's own same-origin media path, as an absolute https link", () => {
    expect(guideMediaSrc(PHOTO, ORIGIN)).toBe(`${ORIGIN}${PHOTO}`);
    for (const bad of [
      "javascript:alert(1)",
      `https://evil.example${PHOTO}`,
      `//evil.example${PHOTO}`,
      "/api/mini/guide-media/../../settings",
      `/api/mini/guide-media/A1B2C3D4E5F6/${TOKEN}`,
      `/api/mini/guide-media/a1b2c3d4e5f6/${TOKEN}?x=1`,
      `${PHOTO}#frag`,
      "data:image/png;base64,AAAA",
      null,
      42,
    ]) {
      expect(guideMediaSrc(bad, ORIGIN), String(bad)).toBe("");
    }
  });

  it("splits the steps from the videos and drops items with a bad link", () => {
    const { steps, videos } = guideMedia({
      media: [
        { id: "a1b2c3d4e5f6", kind: "photo", url: PHOTO, caption: "<b>مرحله</b>" },
        { id: "c1b2c3d4e5f6", kind: "photo", url: "javascript:alert(1)", caption: "بد" },
        { id: "b1b2c3d4e5f6", kind: "video", url: VIDEO, caption: "" },
      ],
    });
    expect(steps.map((s) => [s.id, s.caption])).toEqual([["a1b2c3d4e5f6", "<b>مرحله</b>"]]);
    expect(videos.map((v) => [v.id, v.title])).toEqual([["b1b2c3d4e5f6", ""]]);
    expect(guideMedia({}).steps).toEqual([]);
  });

  it("counts a guide's photos and videos apart, and falls back to the total for media only a bot holds", () => {
    const photo = { id: "a1b2c3d4e5f6", kind: "photo" as const, url: PHOTO, caption: "" };
    const video = { id: "b1b2c3d4e5f6", kind: "video" as const, url: VIDEO, caption: "" };
    expect(mediaCountText({ media_count: 5, media: [photo, photo, photo, photo, video] })).toBe("۴ عکس، ۱ ویدیو");
    expect(mediaCountText({ media_count: 2, media: [photo, photo] })).toBe("۲ عکس");
    expect(mediaCountText({ media_count: 1, media: [video] })).toBe("۱ ویدیو");
    expect(mediaCountText({ media_count: 3 })).toBe("۳ عکس یا ویدیو");
    expect(mediaCountText({ media_count: 0, media: [] })).toBe("");
  });
});

describe("slideshow movement", () => {
  it("never leaves the first or last step", () => {
    expect(clampStep(-1, 3)).toBe(0);
    expect(clampStep(5, 3)).toBe(2);
    expect(clampStep(1.7, 3)).toBe(1);
    expect(clampStep(Number.NaN, 3)).toBe(0);
    expect(clampStep(2, 0)).toBe(0);
  });

  it("moves forward with the left arrow in a right-to-left page and with the right arrow otherwise", () => {
    expect(stepForKey("ArrowLeft", 0, 3, true)).toBe(1);
    expect(stepForKey("ArrowRight", 1, 3, true)).toBe(0);
    expect(stepForKey("ArrowRight", 0, 3, false)).toBe(1);
    expect(stepForKey("ArrowLeft", 2, 3, true)).toBe(2);
    expect(stepForKey("Home", 2, 3, true)).toBe(0);
    expect(stepForKey("End", 0, 3, true)).toBe(2);
    expect(stepForKey("Enter", 0, 3, true)).toBeNull();
  });

  it("reads a horizontal swipe in reading order and ignores taps and scrolls", () => {
    expect(swipeStep(80, 5, true)).toBe(1);
    expect(swipeStep(-80, 5, true)).toBe(-1);
    expect(swipeStep(-80, 5, false)).toBe(1);
    expect(swipeStep(10, 0, true)).toBe(0);
    expect(swipeStep(60, 120, true)).toBe(0);
  });

  it("counts the steps in Persian digits", () => {
    expect(stepLabel(1, 5)).toBe("مرحلهٔ ۲ از ۵");
  });
});
