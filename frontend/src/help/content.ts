/**
 * Reads the guide from docs/guide at build time (the pages are statically generated, so nothing
 * here runs in the browser or on the server that serves the export).
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { navTopics, type HelpCatalogFile, type HelpTopic } from "./catalog";
import { stripFrontMatter } from "./markdown";

/** The Markdown page that introduces the guide at /help/. */
export const INDEX_PAGE = "index";

// `next build` runs from frontend/, the guide sits next to it in the repository.
const GUIDE_DIR = join(process.cwd(), "..", "docs", "guide");

export function loadCatalog(): HelpCatalogFile {
  return JSON.parse(readFileSync(join(GUIDE_DIR, "topics.json"), "utf8")) as HelpCatalogFile;
}

export function loadTopics(): HelpTopic[] {
  return navTopics(loadCatalog());
}

/** The body of the page named `pageId` (a topic id, or `index`); a missing file fails the build. */
export function loadPageBody(pageId: string): string {
  return stripFrontMatter(readFileSync(join(GUIDE_DIR, "pages", `${pageId}.md`), "utf8"));
}
