"use client";

/**
 * Keeps the selected tab of a scrolling tab strip in view. A strip that does not fit scrolls sideways
 * (see the `.tabs__tab` rules in globals.css), so a tab chosen by a link, a reload or the keyboard can
 * start out of sight.
 */

import { useEffect } from "react";

/** Room kept beside the selected tab so its neighbour peeks out and the scroll arrow never covers it. */
const REVEAL_MARGIN = 24;
const SELECTED_TAB = '[role="tab"][aria-selected="true"]';
const TAB_SCROLLER = ".scroll-shadow--horizontal";

type Edges = { left: number; right: number };

/** How far to move `scrollLeft` (negative: toward the left edge) so `tab` sits inside `scroller`; 0 when it already does. */
export function revealOffset(scroller: Edges, tab: Edges, margin = REVEAL_MARGIN): number {
  if (tab.left < scroller.left + margin) return tab.left - scroller.left - margin;
  if (tab.right > scroller.right - margin) return tab.right - scroller.right + margin;
  return 0;
}

function revealTab(tab: Element): void {
  const scroller = tab.closest<HTMLElement>(TAB_SCROLLER);
  if (!scroller || scroller.scrollWidth <= scroller.clientWidth) return;
  const offset = revealOffset(scroller.getBoundingClientRect(), tab.getBoundingClientRect());
  if (offset !== 0) scroller.scrollLeft += offset;
}

/** Reveals the selected tab(s) among the nodes that were added or whose selection changed. */
export function revealSelectedTabs(records: ReadonlyArray<Pick<MutationRecord, "type" | "target" | "addedNodes">>): void {
  for (const record of records) {
    if (record.type === "attributes") {
      if (record.target instanceof Element && record.target.matches(SELECTED_TAB)) revealTab(record.target);
      continue;
    }
    record.addedNodes.forEach((node) => {
      if (!(node instanceof Element)) return;
      if (node.matches(SELECTED_TAB)) revealTab(node);
      else node.querySelectorAll(SELECTED_TAB).forEach(revealTab);
    });
  }
}

/** Mount once in the page frame: covers every tab strip, in pages and in dialogs. */
export function useKeepSelectedTabVisible(): void {
  useEffect(() => {
    let pending: MutationRecord[] = [];
    let frame = 0;
    const flush = () => {
      frame = 0;
      const records = pending;
      pending = [];
      revealSelectedTabs(records);
    };
    const observer = new MutationObserver((records) => {
      pending.push(...records);
      if (!frame) frame = requestAnimationFrame(flush);
    });
    observer.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["aria-selected"] });
    return () => {
      observer.disconnect();
      if (frame) cancelAnimationFrame(frame);
    };
  }, []);
}
