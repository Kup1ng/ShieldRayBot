import { existsSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { groupTone, groupTopics, navTopics, topicHref, topicIcon, type HelpCatalogFile } from "./catalog";
import { INDEX_PAGE, loadCatalog, loadPageBody, loadTopics } from "./content";

const FALLBACK = topicIcon("no-such-icon");

describe("the guide catalog (docs/guide/topics.json)", () => {
  const catalog = loadCatalog();

  it("lists every topic once, in the navigation order", () => {
    expect(new Set(catalog.nav_order).size).toBe(catalog.nav_order.length);
    expect([...catalog.nav_order].sort()).toEqual(Object.keys(catalog.topics).sort());
    expect(loadTopics().map((topic) => topic.id)).toEqual(catalog.nav_order);
  });

  it("gives every topic a Markdown page, a known icon and a group tone, and the home page exists", () => {
    for (const topic of loadTopics()) {
      expect(() => loadPageBody(topic.id), topic.id).not.toThrow();
      expect(topicIcon(topic.icon), `${topic.id} icon`).not.toBe(FALLBACK);
      expect(groupTone(topic.nav_group), `${topic.id} group`).not.toBe("gray");
      expect(topicHref(topic)).toBe(`/help/${topic.slug}/`);
    }
    expect(loadPageBody(INDEX_PAGE).length).toBeGreaterThan(0);
  });

  it("has a Markdown page for every file in the pages folder", () => {
    const ids = new Set([...catalog.nav_order, INDEX_PAGE]);
    for (const id of ids) expect(existsSync(join(process.cwd(), "..", "docs", "guide", "pages", `${id}.md`)), id).toBe(true);
  });

  it("groups topics by nav_group in order of first appearance and keeps the order inside a group", () => {
    const groups = groupTopics(loadTopics());
    expect(groups.map((group) => group.title)).toEqual(["شروع", "سیستم", "فروشگاه", "پاسارگارد", "کمک"]);
    expect(groups.flatMap((group) => group.topics).map((topic) => topic.id).sort()).toEqual([...catalog.nav_order].sort());
    const system = groups.find((group) => group.title === "سیستم");
    expect(system?.topics.map((topic) => topic.id)).toEqual(catalog.nav_order.filter((id) => catalog.topics[id].nav_group === "سیستم"));
  });

  it("refuses a nav entry that has no topic", () => {
    const broken: HelpCatalogFile = { nav_order: ["ghost"], topics: {} };
    expect(() => navTopics(broken)).toThrow(/ghost/);
  });
});
