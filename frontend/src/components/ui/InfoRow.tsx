import { useLayoutEffect, useRef, useState, type ReactNode } from "react";

import { IconTile, type TileTone } from "./IconTile";

type InfoRowProps = {
  icon: string;
  tone?: TileTone;
  label: ReactNode;
  value?: ReactNode;
  /** Optional control at the row's end (copy button, "افزایش" pill, chevron…). */
  action?: ReactNode;
  /**
   * A smaller form of `action` (the pill's icon alone). With it, «label: value» keeps one line: the row
   * shows `action` while the text fits beside it and this form once it would not.
   */
  compactAction?: ReactNode;
  className?: string;
};

/** The one-line width of the text in `box`, read by switching off wrapping for the measurement only. */
function oneLineWidth(box: HTMLElement): number {
  const wrap = box.style.whiteSpace;
  box.style.whiteSpace = "nowrap";
  const width = box.scrollWidth;
  box.style.whiteSpace = wrap;
  return width;
}

/**
 * Whether the row must use its compact action so «label: value» keeps one line. The full action's width
 * is remembered while it shows, so the row returns to it as soon as the text would fit again.
 */
function useCompactAction(enabled: boolean) {
  const boxRef = useRef<HTMLParagraphElement>(null);
  const actionRef = useRef<HTMLDivElement>(null);
  const fullWidth = useRef(0);
  const [compact, setCompact] = useState(false);

  useLayoutEffect(() => {
    const el = boxRef.current;
    if (!enabled || !el) return;
    const check = () => {
      if (!actionRef.current) return;
      const shown = actionRef.current.offsetWidth;
      if (!compact) fullWidth.current = shown;
      // The room the text would have beside the full action.
      const room = el.clientWidth + (compact ? shown - fullWidth.current : 0);
      setCompact(oneLineWidth(el) > room + 0.5);
    };
    check();
    const resize = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(check);
    resize?.observe(el);
    // A new balance changes the text without changing the box.
    const edit = typeof MutationObserver === "undefined" ? null : new MutationObserver(check);
    edit?.observe(el, { characterData: true, childList: true, subtree: true });
    return () => {
      resize?.disconnect();
      edit?.disconnect();
    };
  }, [enabled, compact]);

  return { boxRef, actionRef, compact };
}

/**
 * Figma "Tag-base": icon tile + «label: value» on a neutral inset row. The value wraps rather
 * than truncating (amounts must be read in full) and sits in its own bidi-isolated span; with a
 * `compactAction` the action gives way first, and the text wraps only if even that is not enough.
 */
export function InfoRow({ icon, tone, label, value, action, compactAction, className = "" }: InfoRowProps) {
  const hasValue = value !== undefined && value !== null && value !== "";
  const { boxRef, actionRef, compact } = useCompactAction(Boolean(compactAction));
  const shownAction = compactAction && compact ? compactAction : action;
  return (
    <div className={`inset-tile flex min-h-12 items-center gap-2 rounded-lg p-2 ${className}`}>
      <IconTile icon={icon} tone={tone} />
      <p ref={boxRef} className="min-w-0 flex-1 text-sm leading-5 text-foreground/75">
        <span>{label}</span>
        {hasValue ? (
          <>
            <span aria-hidden>: </span>
            <bdi className="font-semibold text-foreground">{value}</bdi>
          </>
        ) : null}
      </p>
      {shownAction ? (
        <div ref={actionRef} className="flex shrink-0 items-center">
          {shownAction}
        </div>
      ) : null}
    </div>
  );
}
