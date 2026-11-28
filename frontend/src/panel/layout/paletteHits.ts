/** What the command palette shows and remembers: validated search hits and the recently chosen ones. */

export type PaletteHit = { label: string; where: string; href: string };

export const RECENT_STORAGE_KEY = "shieldray-panel-search-recent";
export const RECENT_LIMIT = 5;
export const RESULT_LIMIT = 12;

// One leading slash, then no second slash or backslash (browsers read "/\x" as "//x"), no
// whitespace or control characters (they are stripped from a URL, so "/\t/x" would become "//x").
const SAME_SITE_PATH = /^\/(?![/\\])[^\s\\\x00-\x1f\x7f]*$/;

/** True for a path on this site; anything else (another origin, a scheme, `//host`) is refused. */
export function isSameSitePath(href: unknown): href is string {
  return typeof href === "string" && SAME_SITE_PATH.test(href);
}

/** A hit the palette may show, or null when it is malformed or leaves the site. */
export function toHit(value: unknown): PaletteHit | null {
  if (!value || typeof value !== "object") return null;
  const { label, where, href } = value as Record<string, unknown>;
  if (typeof label !== "string" || !label.trim() || typeof where !== "string" || !isSameSitePath(href)) return null;
  return { label, where, href };
}

/** The valid hits of a `/panel-search` answer, in the server's order. */
export function parseHits(payload: unknown): PaletteHit[] {
  const list = payload && typeof payload === "object" ? (payload as { results?: unknown }).results : null;
  if (!Array.isArray(list)) return [];
  const hits: PaletteHit[] = [];
  for (const item of list) {
    const hit = toHit(item);
    if (hit) hits.push(hit);
    if (hits.length >= RESULT_LIMIT) break;
  }
  return hits;
}

/** The remembered choices, newest first. Storage may be missing or hold anything. */
export function readRecents(): PaletteHit[] {
  try {
    const raw = window.localStorage.getItem(RECENT_STORAGE_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(parsed)) return [];
    const hits: PaletteHit[] = [];
    for (const item of parsed) {
      const hit = toHit(item);
      if (hit && !hits.some((seen) => seen.href === hit.href)) hits.push(hit);
    }
    return hits.slice(0, RECENT_LIMIT);
  } catch {
    return [];
  }
}

/** Put a chosen hit first; the same page is kept once and the list stays short. */
export function rememberHit(hit: PaletteHit): void {
  const next = [hit, ...readRecents().filter((seen) => seen.href !== hit.href)].slice(0, RECENT_LIMIT);
  try {
    window.localStorage.setItem(RECENT_STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Private mode or blocked storage: the palette works the same without "recent".
  }
}
