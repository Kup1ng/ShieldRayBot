/** Client-side filter of the guide's topic list: title, aliases and summary, Persian-aware. */
import type { HelpTopic } from "./catalog";

/** Arabic letter forms and diacritics fold into the Persian ones people type. */
export function normalizeQuery(text: string): string {
  return text
    .toLowerCase()
    .replace(/ي/g, "ی")
    .replace(/ك/g, "ک")
    .replace(/[ً-ٟ]/g, "")
    .trim();
}

const MIN_PART_LENGTH = 2;

function scoreTopic(query: string, parts: string[], topic: HelpTopic): number {
  const title = normalizeQuery(topic.title);
  const summary = normalizeQuery(topic.summary);
  const aliases = normalizeQuery(topic.aliases.join(" "));
  let score = 0;
  if (title === query) score += 100;
  if (title.startsWith(query)) score += 80;
  if (title.includes(query)) score += 50;
  if (aliases.includes(query)) score += 45;
  if (summary.includes(query)) score += 25;
  for (const part of parts) {
    if (title.includes(part)) score += 12;
    if (aliases.includes(part)) score += 10;
    if (summary.includes(part)) score += 6;
  }
  return score;
}

/** Topics matching `query`, best first; an empty query matches nothing (the caller shows the whole list). */
export function searchTopics(query: string, topics: HelpTopic[]): HelpTopic[] {
  const normalized = normalizeQuery(query);
  if (!normalized) return [];
  const parts = normalized.split(/\s+/).filter((part) => part.length >= MIN_PART_LENGTH);
  return topics
    .map((topic) => ({ topic, score: scoreTopic(normalized, parts, topic) }))
    .filter((hit) => hit.score > 0)
    .sort((a, b) => b.score - a.score)
    .map((hit) => hit.topic);
}
