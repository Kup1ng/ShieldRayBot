"use client";

import { Toast, ToastContent, ToastDescription, ToastTitle, type ToastContentValue } from "@heroui/react";
import type { CSSProperties } from "react";

import { Icon } from "@/icons/Icon";

import { TONE_TILE, TONE_TITLE, type FeedbackTone } from "./tones";
import { CloseGlyph } from "@/components/ui/Glyphs";

const VARIANT_TONE: Record<NonNullable<ToastContentValue["variant"]>, FeedbackTone> = {
  default: "info",
  accent: "accent",
  success: "success",
  warning: "warning",
  danger: "danger",
};

const TONE_ICON: Record<FeedbackTone, string> = {
  info: "solar:info-circle-bold",
  accent: "solar:info-circle-bold",
  success: "solar:check-circle-bold",
  warning: "solar:danger-triangle-bold",
  danger: "solar:danger-circle-bold",
};

/** A white card washed with the tone from the start edge, as in the Figma alerts. */
const TOAST_WASH: Record<FeedbackTone, string> = {
  info: "",
  accent: "bg-gradient-to-l from-accent/10 via-transparent",
  success: "bg-gradient-to-l from-success/12 via-transparent",
  warning: "bg-gradient-to-l from-warning/14 via-transparent",
  danger: "bg-gradient-to-l from-danger/10 via-transparent",
};

// The Mini App's top bar (MiniShell's GlassBar): 72px tall, the shell's width (480px less its px-4
// gutters, from the spacing token), 24px below the safe area. A toast there covers the bar exactly.
const BAR_WIDTH = "min(calc(480px - var(--spacing) * 8), calc(100% - var(--spacing) * 8))";
// HeroUI fixes a phone-width region at 100vw - 2rem; the bar's own width replaces it.
const BAR_REGION: CSSProperties = { top: "calc(var(--mini-safe-top) + 24px)", width: BAR_WIDTH, minWidth: BAR_WIDTH };

/**
 * Figma "Alerts" toasts: tone icon tile at the start, the message in the tone colour, a close
 * button at the end. Uses HeroUI's global queue, so `toast.success(...)` etc. render here.
 * With `fitBar` (the Mini App) every toast is exactly the top bar's box and its text keeps to two
 * lines, so a long message never makes it bigger.
 */
export function AppToastProvider({ placement = "top", fitBar = false }: { placement?: "top" | "bottom"; fitBar?: boolean }) {
  return (
    <Toast.Provider placement={placement} width={fitBar ? BAR_WIDTH : "min(440px, calc(100vw - 32px))"} style={fitBar ? BAR_REGION : undefined}>
      {({ toast: item }) => {
        const content = item.content as ToastContentValue;
        const tone = VARIANT_TONE[content.variant ?? "default"];
        return (
          <Toast
            toast={item}
            variant={content.variant}
            className={`!rounded-xl !border-0 !bg-overlay !p-0 shadow-[var(--glass-shadow)] ${fitBar ? "!h-[72px] !min-h-0 overflow-hidden" : ""}`}
          >
            <div className={`flex w-full items-center gap-3 rounded-xl pe-10 ${fitBar ? "h-full px-4" : "p-3"} ${TOAST_WASH[tone]}`}>
              <span
                aria-hidden
                className={`inline-flex shrink-0 items-center justify-center rounded-lg ${fitBar ? "size-10" : "size-12"} ${TONE_TILE[tone]}`}
              >
                <Icon name={TONE_ICON[tone]} size={fitBar ? 22 : 24} />
              </span>
              <ToastContent className="min-w-0 flex-1">
                {content.title ? (
                  <ToastTitle className={`!text-sm font-semibold ${fitBar ? "!leading-5 line-clamp-2" : "!leading-6"} ${TONE_TITLE[tone]}`}>
                    {content.title}
                  </ToastTitle>
                ) : null}
                {content.description ? (
                  <ToastDescription className={`!text-xs !leading-5 text-muted ${fitBar ? "line-clamp-1" : ""}`}>{content.description}</ToastDescription>
                ) : null}
              </ToastContent>
            </div>
            <Toast.CloseButton aria-label="بستن" className="absolute end-3 top-1/2 -translate-y-1/2 !border-none !bg-transparent opacity-100">
              <CloseGlyph />
            </Toast.CloseButton>
          </Toast>
        );
      }}
    </Toast.Provider>
  );
}
