import type { NavItem } from "../core/session";

/**
 * Whether the sidebar marks `item` as the page you are on. An item with `tabs` is lit on its own address only
 * for those `?tab=` values ("" = no tab), so two areas of one page (bot settings, «مشتری و سرویس») each light
 * their own entry; the others follow their address and `match` prefixes.
 */
export function isCurrentNavItem(item: NavItem, path: string, search: string): boolean {
  const [hrefPath, hrefQuery] = item.href.split("?");
  if (item.tabs.length && path === hrefPath) return item.tabs.includes(new URLSearchParams(search).get("tab") ?? "");
  if (hrefQuery && path === hrefPath) return search.includes(hrefQuery);
  if (path === hrefPath) return true;
  return item.match.some((prefix) => prefix !== "/" && (path === prefix || path.startsWith(`${prefix}/`)));
}
