"use client";

/** The in-page table of contents: HeroUI Pro's `FloatingToc` on wide screens, following the reader down the page. */

import { FloatingToc } from "@heroui-pro/react/floating-toc";
import { useEffect, useState } from "react";

import type { HeadingRef } from "./markdown";

const MARKER_OFFSET = "-96px 0px -60% 0px";

/** The id of the heading the reader is at: the last one that has scrolled past the top bar. */
function useActiveHeading(ids: string[]): string {
  const [active, setActive] = useState(ids[0] ?? "");
  useEffect(() => {
    if (typeof IntersectionObserver === "undefined" || !ids.length) return;
    const above = new Set<string>();
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting || entry.boundingClientRect.top < 0) above.add(entry.target.id);
          else above.delete(entry.target.id);
        }
        const current = [...ids].reverse().find((id) => above.has(id));
        if (current) setActive(current);
      },
      { rootMargin: MARKER_OFFSET },
    );
    for (const id of ids) {
      const element = document.getElementById(id);
      if (element) observer.observe(element);
    }
    return () => observer.disconnect();
  }, [ids]);
  return active;
}

function goTo(id: string): void {
  const element = document.getElementById(id);
  if (!element) return;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  element.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
  window.history.replaceState(null, "", `#${encodeURIComponent(id)}`);
}

export function OnThisPage({ headings }: { headings: HeadingRef[] }) {
  const ids = headings.map((heading) => heading.id);
  const active = useActiveHeading(ids);
  if (headings.length < 2) return null;
  return (
    // Fixed at the edge opposite the sidebar; only where the column leaves room for it.
    <nav aria-label="در این صفحه" className="fixed top-1/2 left-3 z-10 hidden -translate-y-1/2 min-[1400px]:block">
      <FloatingToc placement="left">
        <FloatingToc.Trigger aria-label="فهرست این صفحه">
          {headings.map((heading) => (
            <FloatingToc.Bar key={heading.id} active={heading.id === active} level={heading.level - 1} />
          ))}
        </FloatingToc.Trigger>
        <FloatingToc.Content>
          {headings.map((heading) => (
            <FloatingToc.Item key={heading.id} active={heading.id === active} level={heading.level - 1} onClick={() => goTo(heading.id)}>
              {heading.text}
            </FloatingToc.Item>
          ))}
        </FloatingToc.Content>
      </FloatingToc>
    </nav>
  );
}
