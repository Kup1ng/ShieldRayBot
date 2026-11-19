"use client";

/**
 * Copy-to-clipboard feedback shared by the panel and the Mini App: after a successful copy the
 * copy glyph turns into a green check for a moment, then returns.
 */
import { Button, Tooltip } from "@heroui/react";
import { useCallback, useEffect, useRef, useState } from "react";

import { Icon } from "@/icons/Icon";
import { copyText } from "@/lib/clipboard";

/** How long the green check stays before the copy glyph returns. */
export const COPIED_MS = 1600;

const COPY_ICON = "solar:copy-linear";
const CHECK_ICON = "solar:check-circle-bold";

// Both glyphs share one grid cell so the wrapper keeps the glyph's size; only transform and
// opacity animate. The check pops in with a slight overshoot.
const GLYPH = "[grid-area:1/1] transition-[transform,opacity] duration-300";
const POP = "ease-[cubic-bezier(0.34,1.56,0.64,1)]";

export function useCopyFeedback(): { copied: boolean; copy: (text: unknown) => Promise<boolean> } {
  const [copied, setCopied] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  const copy = useCallback(async (text: unknown) => {
    const ok = await copyText(text);
    if (ok) {
      clearTimeout(timer.current);
      setCopied(true);
      timer.current = setTimeout(() => setCopied(false), COPIED_MS);
    }
    return ok;
  }, []);
  return { copied, copy };
}

type CopyGlyphProps = {
  copied: boolean;
  size?: number;
  /** The resting glyph; defaults to the copy icon. */
  icon?: string;
  className?: string;
};

/** The copy glyph, swapped for a green check while `copied` is true; announces the copy. */
export function CopyGlyph({ copied, size = 20, icon = COPY_ICON, className }: CopyGlyphProps) {
  return (
    <span className={`inline-grid shrink-0 place-items-center ${className ?? ""}`} data-copied={copied || undefined}>
      <Icon
        name={icon}
        size={size}
        className={`${GLYPH} ease-out ${copied ? "-rotate-45 scale-50 opacity-0" : "rotate-0 scale-100 opacity-100"}`}
      />
      <Icon
        name={CHECK_ICON}
        size={size}
        className={`${GLYPH} ${POP} text-success ${copied ? "rotate-0 scale-100 opacity-100" : "rotate-45 scale-50 opacity-0"}`}
      />
      <span className="sr-only" role="status" aria-live="polite">
        {copied ? "کپی شد" : ""}
      </span>
    </span>
  );
}

type CopyButtonProps = {
  value: unknown;
  /** Accessible name and tooltip, e.g. «کپی لینک». */
  label: string;
  size?: "sm" | "md" | "lg";
  iconSize?: number;
  variant?: "ghost" | "tertiary" | "outline" | "secondary";
  className?: string;
  /** Called when the clipboard refused the copy, to show an error. */
  onFail?: () => void;
};

type CopyTextButtonProps = {
  value: unknown;
  /** The visible text, e.g. «کپی» or «کپی لینک»; it reads «کپی شد» for a moment after copying. */
  children: string;
  /** Accessible name when the visible text alone is ambiguous, e.g. «کپی {token}». */
  ariaLabel?: string;
  size?: "sm" | "md" | "lg";
  iconSize?: number;
  variant?: "ghost" | "tertiary" | "outline" | "secondary";
  className?: string;
  onFail?: () => void;
};

/** A labelled copy button: the glyph becomes the green check and the text «کپی شد». */
export function CopyTextButton({ value, children, ariaLabel, size = "sm", iconSize = 16, variant = "outline", className, onFail }: CopyTextButtonProps) {
  const { copied, copy } = useCopyFeedback();
  return (
    <Button
      size={size}
      variant={variant}
      aria-label={ariaLabel}
      className={className}
      onPress={async () => {
        if (!(await copy(value))) onFail?.();
      }}
    >
      <CopyGlyph copied={copied} size={iconSize} />
      {copied ? "کپی شد" : children}
    </Button>
  );
}

/** Icon-only copy button with the check feedback. */
export function CopyButton({ value, label, size = "sm", iconSize = 18, variant = "ghost", className, onFail }: CopyButtonProps) {
  const { copied, copy } = useCopyFeedback();
  return (
    <Tooltip delay={600}>
      <Button
        isIconOnly
        size={size}
        variant={variant}
        aria-label={label}
        className={className}
        onPress={async () => {
          if (!(await copy(value))) onFail?.();
        }}
      >
        <CopyGlyph copied={copied} size={iconSize} />
      </Button>
      <Tooltip.Content>
        <p>{copied ? "کپی شد" : label}</p>
      </Tooltip.Content>
    </Tooltip>
  );
}
