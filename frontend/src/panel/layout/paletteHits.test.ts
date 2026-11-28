import { afterEach, describe, expect, it, vi } from "vitest";

import { RECENT_LIMIT, RESULT_LIMIT, isSameSitePath, parseHits, readRecents, rememberHit } from "./paletteHits";
import { SEARCH_QUERY_LIMIT, normalizeQuery } from "./usePanelSearch";

afterEach(() => {
  window.localStorage.clear();
  vi.restoreAllMocks();
});

describe("same-site paths", () => {
  it("accepts a path with a query and refuses everything that can leave the site", () => {
    expect(isSameSitePath("/settings?tab=messages")).toBe(true);
    expect(isSameSitePath("/")).toBe(true);
    for (const href of ["https://evil.example", "//evil.example", "/\\evil.example","/\t/evil.example", "/\n/evil.example", "javascript:alert(1)", "settings", "", null, 5]) {
      expect(isSameSitePath(href)).toBe(false);
    }
  });
});

describe("search answers", () => {
  it("keeps only well-formed same-site hits, at most the server's limit", () => {
    const many = Array.from({ length: 20 }, (_, i) => ({ label: `L${i}`, where: "جا", href: `/p${i}` }));
    expect(parseHits({ results: many })).toHaveLength(RESULT_LIMIT);
    expect(parseHits({ results: [{ label: "x", where: "y", href: "//evil.example" }, { label: "", where: "y", href: "/a" }] })).toEqual([]);
    expect(parseHits(null)).toEqual([]);
    expect(parseHits({ results: "nope" })).toEqual([]);
  });

  it("cuts the query to 60 characters without splitting a surrogate pair", () => {
    expect(normalizeQuery("  متن  ")).toBe("متن");
    expect(Array.from(normalizeQuery("😀".repeat(70)))).toHaveLength(SEARCH_QUERY_LIMIT);
    expect(() => encodeURIComponent(normalizeQuery("😀".repeat(70)))).not.toThrow();
  });
});

describe("recent hits", () => {
  it("keeps the newest five, each page once", () => {
    for (let i = 0; i < 8; i += 1) rememberHit({ label: `L${i}`, where: "جا", href: `/p${i}` });
    rememberHit({ label: "L5 again", where: "جا", href: "/p5" });
    const hrefs = readRecents().map((hit) => hit.href);
    expect(hrefs).toEqual(["/p5", "/p7", "/p6", "/p4", "/p3"]);
    expect(hrefs).toHaveLength(RECENT_LIMIT);
  });

  it("reads nothing, and does not throw, when storage fails", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(readRecents()).toEqual([]);
  });
});
