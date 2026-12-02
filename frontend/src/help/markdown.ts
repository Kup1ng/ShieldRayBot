/**
 * Helpers around the guide's Markdown files (docs/guide/pages): front matter, the `:::tip` boxes
 * and heading anchors that plain Markdown does not have, and the check every link goes through.
 */
import { HELP_ROOT } from "./catalog";

export type CalloutTone = "tip" | "warn" | "error" | "info";

export type HeadingRef = { id: string; level: 2 | 3; text: string };

/** A run of Markdown, or a box. A run that starts with a `##` / `###` heading carries its anchor. */
export type GuideBlock =
  | { kind: "markdown"; text: string; heading?: HeadingRef }
  | { kind: "callout"; tone: CalloutTone; text: string };

const CALLOUT_OPEN = /^:::(tip|warn|error|info)\s*$/;
const CALLOUT_CLOSE = /^:::\s*$/;
const FENCE = /^```/;
const HEADING = /^(#{2,3}) +(.+?)\s*#*\s*$/;
const FRONT_MATTER = /^---\n[\s\S]*?\n---\n?/;

/** The page body without its `---` front matter and BOM; line endings become `\n`. */
export function stripFrontMatter(source: string): string {
  const text = source.replace(/^﻿/, "").replace(/\r\n?/g, "\n");
  return text.replace(FRONT_MATTER, "").replace(/^\n+/, "");
}

/** Heading text as the reader sees it: inline Markdown marks and link targets removed. */
export function plainText(inline: string): string {
  return inline
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/[`*_~]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

/** An id from heading text: letters and digits of any script, other runs become one hyphen. */
export function headingSlug(text: string): string {
  const slug = plainText(text)
    .toLowerCase()
    .replace(/[^\p{L}\p{M}\p{N}_-]+/gu, "-")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "");
  return slug || "section";
}

/** Splits a page into runs of Markdown and boxes; headings inside a fenced code block are not headings. */
export function splitBlocks(body: string): GuideBlock[] {
  const blocks: GuideBlock[] = [];
  const used = new Map<string, number>();
  let run: string[] = [];
  let heading: HeadingRef | undefined;
  let inFence = false;

  const flush = () => {
    const text = run.join("\n").trim();
    if (text) blocks.push({ kind: "markdown", text, ...(heading ? { heading } : {}) });
    run = [];
    heading = undefined;
  };

  const lines = body.replace(/\r\n?/g, "\n").split("\n");
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (FENCE.test(line)) inFence = !inFence;
    const open = inFence ? null : CALLOUT_OPEN.exec(line.trim());
    if (open) {
      flush();
      const inner: string[] = [];
      for (i++; i < lines.length && !CALLOUT_CLOSE.test(lines[i]); i++) inner.push(lines[i]);
      blocks.push({ kind: "callout", tone: open[1] as CalloutTone, text: inner.join("\n").trim() });
      continue;
    }
    const match = inFence ? null : HEADING.exec(line);
    if (match) {
      flush();
      const text = plainText(match[2]);
      const base = headingSlug(text);
      const seen = used.get(base) ?? 0;
      used.set(base, seen + 1);
      heading = { id: seen ? `${base}-${seen + 1}` : base, level: match[1].length as 2 | 3, text };
    }
    run.push(line);
  }
  flush();
  return blocks;
}

export function headingsOf(blocks: GuideBlock[]): HeadingRef[] {
  return blocks.flatMap((block) => (block.kind === "markdown" && block.heading ? [block.heading] : []));
}

export type ResolvedLink = { href: string; external: boolean };

const SITE_PATH = /^\/(?!\/)/;
const LEGACY_TOPIC_LINK = /^(?:\.\.?\/)*([a-z0-9]+(?:-[a-z0-9]+)*)\/index\.html(#[^\s]*)?$/;
const LEGACY_HOME_LINK = /^(?:\.\.?\/)+(?:index\.html)?(#[^\s]*)?$/;
const WEB_URL = /^https?:\/\/[^\s/]+/i;
const MAIL_URL = /^mailto:[^\s]+$/i;

/**
 * Where a link of a guide page goes, or null when it must not become a link. The pages were
 * written for a static site (`../finance/index.html`); those links map onto `/help/finance/`.
 * Anything with another scheme (`javascript:`, `data:`) is refused.
 */
export function resolveGuideLink(href: string | undefined): ResolvedLink | null {
  const value = (href ?? "").trim();
  if (!value) return null;
  if (value.startsWith("#")) return { href: value, external: false };
  const topic = LEGACY_TOPIC_LINK.exec(value);
  if (topic) return { href: `${HELP_ROOT}${topic[1]}/${topic[2] ?? ""}`, external: false };
  const home = LEGACY_HOME_LINK.exec(value);
  if (home) return { href: `${HELP_ROOT}${home[1] ?? ""}`, external: false };
  if (SITE_PATH.test(value)) return { href: value, external: false };
  if (WEB_URL.test(value) || MAIL_URL.test(value)) return { href: value, external: true };
  return null;
}
