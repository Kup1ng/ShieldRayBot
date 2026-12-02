"use client";

/**
 * The second level of a two-level menu: a vertical list beside the page content (between the content
 * and the main sidebar), under the top-level tab pill. Below the `lg` width there is no room for a
 * side column, so the same list lies flat and scrolls sideways above the content.
 */

import type { MouseEvent, ReactNode } from "react";

export type SubNavItem = { key: string; label: string; href: string };

/** A fixed column wide enough for the longest label on one line; the content takes the rest. */
const COLUMN = "lg:w-52 lg:shrink-0";

function isPlainClick(event: MouseEvent): boolean {
  return event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey;
}

/** A one-item menu that is already open leads nowhere, so it is not drawn. */
export function subNavVisible(items: SubNavItem[], active: string): boolean {
  return items.length > 1 || (items.length === 1 && items[0]?.key !== active);
}

export function SubNav({ label, items, active, onSelect }: { label: string; items: SubNavItem[]; active: string; onSelect?: (item: SubNavItem) => void }) {
  return (
    <nav aria-label={label} className="mb-4 flex min-w-0 gap-1 overflow-x-auto lg:sticky lg:top-24 lg:mb-0 lg:max-h-[calc(100vh-8rem)] lg:flex-col lg:overflow-x-visible lg:overflow-y-auto lg:p-0.5">
      {items.map((item) => {
        const current = item.key === active;
        return (
          <a
            key={item.key}
            href={item.href}
            aria-current={current ? "page" : undefined}
            onClick={(event) => {
              if (!onSelect || !isPlainClick(event)) return;
              event.preventDefault();
              onSelect(item);
            }}
            className={`shrink-0 rounded-lg px-3 py-2 text-sm whitespace-nowrap outline-none focus-visible:ring-2 focus-visible:ring-focus ${
              current ? "bg-surface font-semibold text-foreground shadow-sm" : "text-muted hover:bg-surface-secondary hover:text-foreground"
            }`}
          >
            {item.label}
          </a>
        );
      })}
    </nav>
  );
}

/** The page content with its second-level menu beside it (above it on a narrow screen). */
export function SubNavLayout({ label, items, active, onSelect, children }: { label: string; items: SubNavItem[]; active: string; onSelect?: (item: SubNavItem) => void; children: ReactNode }) {
  if (!subNavVisible(items, active)) return <>{children}</>;
  return (
    <div className="flex flex-col lg:flex-row lg:gap-6">
      <div className={COLUMN}>
        <SubNav label={label} items={items} active={active} onSelect={onSelect} />
      </div>
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}
