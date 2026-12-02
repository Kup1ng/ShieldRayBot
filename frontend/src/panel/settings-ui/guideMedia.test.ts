import { describe, expect, it } from "vitest";

import { CAPTION_MAX, mediaLabel, safePreview, splitMedia, tidyCaption, uploadProblem, usageText } from "./guideMedia";
import type { GuideMediaItem } from "./types";

const item = (id: string, kind: "photo" | "video"): GuideMediaItem => ({ id, kind, missing: false, preview: null, from_bot: false });

describe("guide media editor rules", () => {
  it("lets only the server's own preview route reach an src", () => {
    const name = `${"a".repeat(32)}.jpg`;
    expect(safePreview(`/settings/guides/media/file/${name}`)).toBe(`/settings/guides/media/file/${name}`);
    expect(safePreview(`/shop-settings/guides/media/file/${"b".repeat(32)}.mp4`)).toBe(`/shop-settings/guides/media/file/${"b".repeat(32)}.mp4`);
    for (const bad of [`https://evil.example/settings/guides/media/file/${name}`, `//evil.example/${name}`, "javascript:alert(1)", `/settings/guides/media/file/../${name}`, null]) {
      expect(safePreview(bad), String(bad)).toBe("");
    }
  });

  it("splits the steps from the videos, each in album order", () => {
    const lists = splitMedia([item("p1", "photo"), item("v1", "video"), item("p2", "photo")]);
    expect(lists.photo.map((m) => m.id)).toEqual(["p1", "p2"]);
    expect(lists.video.map((m) => m.id)).toEqual(["v1"]);
    expect([mediaLabel("photo", 1), mediaLabel("video", 0)]).toEqual(["مرحلهٔ ۲", "ویدیوی ۱"]);
  });

  it("refuses a file of the wrong type or size before uploading it", () => {
    expect(uploadProblem({ type: "image/png", size: 1000 }, "photo")).toBe("");
    expect(uploadProblem({ type: "video/mp4", size: 1000 }, "video")).toBe("");
    expect(uploadProblem({ type: "video/mp4", size: 1000 }, "photo")).toContain("JPG");
    expect(uploadProblem({ type: "image/svg+xml", size: 10 }, "photo")).not.toBe("");
    expect(uploadProblem({ type: "image/jpeg", size: 10 * 1024 * 1024 + 1 }, "photo")).toBe("حجم فایل باید کمتر از ۱۰ مگابایت باشد.");
    expect(uploadProblem({ type: "video/mp4", size: 51 * 1024 * 1024 }, "video")).toBe("حجم فایل باید کمتر از ۵۰ مگابایت باشد.");
    expect(uploadProblem({ type: "video/mp4", size: 0 }, "video")).not.toBe("");
  });

  it("measures a caption the way the server keeps it", () => {
    expect(tidyCaption("  دکمهٔ\n+ را   بزنید ")).toEqual({ value: "دکمهٔ + را بزنید", length: 16, tooLong: false });
    expect(tidyCaption("ا".repeat(CAPTION_MAX)).tooLong).toBe(false);
    expect(tidyCaption("ا".repeat(CAPTION_MAX + 1)).tooLong).toBe(true);
    expect(tidyCaption("😀".repeat(CAPTION_MAX)).tooLong).toBe(false);
    expect(usageText(4)).toBe("۴ از ۱۰ فایل");
  });
});
