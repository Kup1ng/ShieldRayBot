"use client";

import { Button, Tooltip } from "@heroui/react";
import { useSyncExternalStore } from "react";
import { flushSync } from "react-dom";

import { Icon } from "@/icons/Icon";
import { applyTheme, currentTheme, saveTheme, type ThemeMode } from "@/lib/theme";
import { centreOf, revealThemeChange } from "@/lib/themeTransition";

type Listener = () => void;
const listeners = new Set<Listener>();

function subscribe(listener: Listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/**
 * Switch light/dark everywhere on the page and remember it on this device. With an `origin`, the
 * new theme is revealed as a circle growing from that point.
 */
export function setTheme(mode: ThemeMode, onChange?: (mode: ThemeMode) => void, origin: Element | null = null) {
  revealThemeChange(() => {
    applyTheme(mode);
    saveTheme(mode);
    // Commit React's part (the toggle's icon) inside the update so the reveal shows the final page.
    flushSync(() => listeners.forEach((listener) => listener()));
  }, centreOf(origin));
  onChange?.(mode);
}

export function useTheme(): ThemeMode {
  return useSyncExternalStore(subscribe, currentTheme, () => "light");
}

type ThemeToggleProps = {
  /** Extra work after a switch, e.g. repainting Telegram's header. */
  onChange?: (mode: ThemeMode) => void;
  className?: string;
};

const ICON_MOTION = "absolute inset-0 m-auto !size-6 transition-[transform,opacity] duration-500 ease-[cubic-bezier(0.34,1.56,0.64,1)]";

export function ThemeToggle({ onChange, className }: ThemeToggleProps) {
  const mode = useTheme();
  const next: ThemeMode = mode === "dark" ? "light" : "dark";
  const label = next === "dark" ? "حالت تیره" : "حالت روشن";
  const isDark = mode === "dark";
  return (
    <Tooltip delay={600}>
      <Button
        isIconOnly
        variant="ghost"
        aria-label={label}
        data-mode={mode}
        className={className}
        onPress={(event) => setTheme(next, onChange, event.target as Element)}
      >
        <span className="relative block size-6" aria-hidden>
          <Icon
            name="solar:sun-linear"
            size={24}
            className={`${ICON_MOTION} ${isDark ? "rotate-90 scale-50 opacity-0" : "rotate-0 scale-100 opacity-100"}`}
          />
          <Icon
            name="solar:moon-linear"
            size={24}
            className={`${ICON_MOTION} ${isDark ? "rotate-0 scale-100 opacity-100" : "-rotate-90 scale-50 opacity-0"}`}
          />
        </span>
      </Button>
      <Tooltip.Content>
        <p>{label}</p>
      </Tooltip.Content>
    </Tooltip>
  );
}
