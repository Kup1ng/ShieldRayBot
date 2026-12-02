import { fa } from "../core/format";

/** The inbox count as the badges show it: Persian digits, «۹۹+» above 99. */
export function inboxCountLabel(count: number): string {
  return count > 99 ? `${fa(99)}+` : fa(count);
}
