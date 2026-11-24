"use client";

import { useEffect, useRef, type PointerEvent as ReactPointerEvent, type ReactNode, type RefObject } from "react";

type Ref = RefObject<HTMLDivElement | null>;

/** The shortest the thumb gets, so it stays easy to see and to grab on a long list. */
const MIN_THUMB_PX = 32;
type ScrollBoxProps = {
  children: ReactNode;
  className?: string;
};

/** Keeps the thumb's size and place in step with the area's scroll, one paint per frame. */
function useScrollRail(area: Ref, content: Ref, rail: Ref, thumb: Ref): void {
  useEffect(() => {
    const el = area.current;
    const track = rail.current;
    const bar = thumb.current;
    if (!el || !track || !bar) return;
    let frame = 0;
    const paint = () => {
      frame = 0;
      const { scrollHeight, clientHeight, scrollTop } = el;
      const overflow = scrollHeight > clientHeight + 1;
      track.hidden = !overflow;
      if (!overflow) return;
      const height = Math.max(MIN_THUMB_PX, (track.clientHeight * clientHeight) / scrollHeight);
      const top = ((track.clientHeight - height) * scrollTop) / (scrollHeight - clientHeight);
      bar.style.height = `${height}px`;
      bar.style.transform = `translateY(${top}px)`;
    };
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(paint);
    };
    el.addEventListener("scroll", schedule, { passive: true });
    const resize = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(schedule);
    resize?.observe(el);
    if (content.current) resize?.observe(content.current);
    schedule();
    return () => {
      el.removeEventListener("scroll", schedule);
      resize?.disconnect();
      if (frame) cancelAnimationFrame(frame);
    };
  }, [area, content, rail, thumb]);
}

/**
 * A vertical scroll area with its own thin bar on the right edge. A right-to-left page puts the
 * browser's bar on the left and phones hide it, so the native bar is hidden and this rail drawn
 * instead; the thumb can be dragged. Only the thumb's `transform` changes while scrolling.
 */
export function ScrollBox({ children, className = "" }: ScrollBoxProps) {
  const area = useRef<HTMLDivElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const rail = useRef<HTMLDivElement>(null);
  const thumb = useRef<HTMLDivElement>(null);
  useScrollRail(area, content, rail, thumb);

  const drag = (event: ReactPointerEvent<HTMLDivElement>) => {
    const el = area.current;
    const track = rail.current;
    const bar = thumb.current;
    if (!el || !track || !bar) return;
    event.preventDefault();
    bar.setPointerCapture(event.pointerId);
    const startY = event.clientY;
    const startTop = el.scrollTop;
    const ratio = (el.scrollHeight - el.clientHeight) / Math.max(1, track.clientHeight - bar.offsetHeight);
    const move = (next: PointerEvent) => {
      el.scrollTop = startTop + (next.clientY - startY) * ratio;
    };
    const stop = () => {
      bar.removeEventListener("pointermove", move);
      bar.removeEventListener("pointerup", stop);
      bar.removeEventListener("pointercancel", stop);
    };
    bar.addEventListener("pointermove", move);
    bar.addEventListener("pointerup", stop);
    bar.addEventListener("pointercancel", stop);
  };

  return (
    <div className={`relative flex min-h-0 flex-1 flex-col ${className}`}>
      {/* ps-3 keeps the rows clear of the rail on the right (the start side of the page). */}
      <div ref={area} className="scroll-box flex min-h-0 flex-1 flex-col overflow-y-auto overscroll-contain ps-3">
        <div ref={content} className="flex min-h-full flex-col">
          {children}
        </div>
      </div>
      <div ref={rail} aria-hidden hidden className="absolute inset-y-0 right-0 w-1.5 rounded-full bg-foreground/10">
        <div ref={thumb} onPointerDown={drag} className="w-full touch-none rounded-full bg-foreground/40" />
      </div>
    </div>
  );
}
