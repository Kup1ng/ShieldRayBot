/**
 * Topic metadata of the help guide. The list and its order live in docs/guide/topics.json, which
 * app/services/guide_catalog.py reads as well, so the panel's «؟» links and these pages agree.
 */
import type { TileTone } from "@/components/ui/IconTile";

export type HelpTopic = {
  id: string;
  title: string;
  summary: string;
  slug: string;
  /** The panel page the topic explains, as a same-site path. */
  panel: string;
  roles: string[];
  nav_group: string;
  icon: string;
  aliases: string[];
};

/** The shape of docs/guide/topics.json. */
export type HelpCatalogFile = {
  nav_order: string[];
  topics: Record<string, Omit<HelpTopic, "id">>;
};

export type HelpGroup = { title: string; topics: HelpTopic[] };

export const HELP_ROOT = "/help/";
export const HELP_BRAND = "راهنمای شیلدری";

const ROLE_LABELS: Record<string, string> = { owner: "مالک", admin: "ادمین", reseller: "نماینده" };

// Guide icon names (the topic file) -> Solar glyphs.
const TOPIC_ICONS: Record<string, string> = {
  rocket: "solar:rocket-linear",
  shield: "solar:shield-check-linear",
  home: "solar:home-2-linear",
  bell: "solar:bell-linear",
  gear: "solar:settings-linear",
  gauge: "solar:speedometer-middle-linear",
  users: "solar:users-group-rounded-linear",
  wallet: "solar:wallet-linear",
  layers: "solar:layers-linear",
  "life-buoy": "solar:chat-round-dots-linear",
  megaphone: "solar:letter-linear",
  star: "solar:star-linear",
  braces: "solar:code-square-linear",
  bot: "solar:bot-linear",
  network: "solar:users-group-two-rounded-linear",
  tag: "solar:tag-linear",
  inbox: "solar:inbox-linear",
  filter: "solar:filter-linear",
  upload: "solar:upload-linear",
  wrench: "solar:toolbox-linear",
};
const FALLBACK_ICON = "solar:book-2-linear";

const GROUP_TONES: Record<string, TileTone> = {
  شروع: "purple",
  سیستم: "teal",
  فروشگاه: "orange",
  پاسارگارد: "blue",
  کمک: "green",
};

export function topicIcon(name: string): string {
  return TOPIC_ICONS[name] ?? FALLBACK_ICON;
}

export function groupTone(group: string): TileTone {
  return GROUP_TONES[group] ?? "gray";
}

export function roleLabel(role: string): string {
  return ROLE_LABELS[role] ?? role;
}

/** The topics in navigation order; an id in the order without a topic is a mistake in the file. */
export function navTopics(catalog: HelpCatalogFile): HelpTopic[] {
  return catalog.nav_order.map((id) => {
    const topic = catalog.topics[id];
    if (!topic) throw new Error(`help guide: nav_order lists "${id}" but topics has no such entry`);
    return { id, ...topic };
  });
}

/** Topics grouped by `nav_group`, groups in order of first appearance. */
export function groupTopics(topics: HelpTopic[]): HelpGroup[] {
  const groups = new Map<string, HelpTopic[]>();
  for (const topic of topics) {
    const group = topic.nav_group || "سایر";
    groups.set(group, [...(groups.get(group) ?? []), topic]);
  }
  return [...groups].map(([title, items]) => ({ title, topics: items }));
}

export function topicHref(topic: Pick<HelpTopic, "slug">): string {
  return `${HELP_ROOT}${topic.slug}/`;
}
