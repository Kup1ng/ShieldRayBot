import { describe, expect, it } from "vitest";

import { headingSlug, headingsOf, plainText, resolveGuideLink, splitBlocks, stripFrontMatter } from "./markdown";

describe("stripFrontMatter", () => {
  it("drops the front matter, the BOM and Windows line endings", () => {
    expect(stripFrontMatter("﻿---\r\nid: start\r\n---\r\n\r\n## یک\r\nمتن\r\n")).toBe("## یک\nمتن\n");
  });

  it("leaves a page without front matter alone", () => {
    expect(stripFrontMatter("## یک\n")).toBe("## یک\n");
  });
});

describe("headings", () => {
  it("builds an id from Persian and Latin text and ignores inline marks", () => {
    expect(headingSlug("نصب `سریع` در Ubuntu")).toBe("نصب-سریع-در-ubuntu");
    expect(plainText("**مسیر** [پنل](/home) و `x`")).toBe("مسیر پنل و x");
    expect(headingSlug("؟؟")).toBe("section");
  });

  it("gives a repeated heading its own id", () => {
    const blocks = splitBlocks("## چه می‌بیند؟\nالف\n\n## چه می‌بیند؟\nب\n");
    expect(headingsOf(blocks).map((heading) => heading.id)).toEqual(["چه-می-بیند", "چه-می-بیند-2"]);
  });

  it("does not take a comment line inside a code fence for a heading", () => {
    const blocks = splitBlocks("## نصب\n\n```bash\n## not a heading\n```\n");
    expect(headingsOf(blocks).map((heading) => heading.text)).toEqual(["نصب"]);
    expect(blocks).toHaveLength(1);
  });

  it("keeps the level of a ## and a ### heading and skips deeper ones", () => {
    const blocks = splitBlocks("## الف\n### ب\n#### ج\n");
    expect(headingsOf(blocks).map((heading) => [heading.level, heading.text])).toEqual([
      [2, "الف"],
      [3, "ب"],
    ]);
  });
});

describe("splitBlocks", () => {
  it("turns a :::tip box into a callout between two runs of Markdown", () => {
    const blocks = splitBlocks("## الف\nمتن\n\n:::tip\nنکته **مهم**\n:::\n\nبعد\n");
    expect(blocks.map((block) => block.kind)).toEqual(["markdown", "callout", "markdown"]);
    expect(blocks[1]).toEqual({ kind: "callout", tone: "tip", text: "نکته **مهم**" });
  });

  it("knows the four box kinds and ignores one inside a code fence", () => {
    const kinds = ["tip", "warn", "error", "info"].map((kind) => splitBlocks(`:::${kind}\nx\n:::\n`)[0]);
    expect(kinds.map((block) => block.kind === "callout" && block.tone)).toEqual(["tip", "warn", "error", "info"]);
    expect(splitBlocks("```md\n:::tip\nx\n:::\n```\n").map((block) => block.kind)).toEqual(["markdown"]);
  });

  it("closes a box that was never closed at the end of the page", () => {
    expect(splitBlocks(":::warn\nبی‌پایان\n")).toEqual([{ kind: "callout", tone: "warn", text: "بی‌پایان" }]);
  });
});

describe("resolveGuideLink", () => {
  it("maps the static-site links of the pages onto /help/", () => {
    expect(resolveGuideLink("../finance/index.html")).toEqual({ href: "/help/finance/", external: false });
    expect(resolveGuideLink("../settings-bot/index.html#tab")).toEqual({ href: "/help/settings-bot/#tab", external: false });
    expect(resolveGuideLink("../index.html")).toEqual({ href: "/help/", external: false });
  });

  it("keeps same-site paths and in-page anchors", () => {
    expect(resolveGuideLink("/help/plans/")).toEqual({ href: "/help/plans/", external: false });
    expect(resolveGuideLink("/settings?tab=backup")).toEqual({ href: "/settings?tab=backup", external: false });
    expect(resolveGuideLink("#نصب")).toEqual({ href: "#نصب", external: false });
  });

  it("marks web addresses as external", () => {
    expect(resolveGuideLink("https://example.com/a")).toEqual({ href: "https://example.com/a", external: true });
  });

  it("refuses other schemes, protocol-relative addresses and nothing", () => {
    for (const bad of ["javascript:alert(1)", "JaVaScRiPt:alert(1)", "data:text/html,x", "//evil.example/x", "vbscript:x", "", undefined]) {
      expect(resolveGuideLink(bad), String(bad)).toBeNull();
    }
  });
});
