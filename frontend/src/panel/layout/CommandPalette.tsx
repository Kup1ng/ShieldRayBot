"use client";

/** The top bar's search: Ctrl+K opens a palette over every page and setting this staff member may open. */

import { Button, Kbd, Tooltip } from "@heroui/react";
import { Command } from "@heroui-pro/react";
import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore, type ReactNode } from "react";

import { Icon } from "@/icons/Icon";

import { RESULT_LIMIT, isSameSitePath, readRecents, rememberHit, type PaletteHit } from "./paletteHits";
import { usePanelSearch, type PanelSearchState } from "./usePanelSearch";

const TEXT_FIELD_TAGS = new Set(["INPUT", "TEXTAREA", "SELECT"]);

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return TEXT_FIELD_TAGS.has(target.tagName) || target.isContentEditable || target.closest('[role="dialog"]') !== null;
}

/** Ctrl+K / Cmd+K from anywhere (also on a Persian keyboard layout), «/» outside text fields and dialogs. */
function isOpenShortcut(event: KeyboardEvent): boolean {
  if (event.isComposing || event.repeat || event.defaultPrevented) return false;
  if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey) {
    return event.code === "KeyK" || event.key.toLowerCase() === "k";
  }
  return event.key === "/" && !event.ctrlKey && !event.metaKey && !event.altKey && !isTypingTarget(event.target);
}

/** Typing starts at once: the dialog would otherwise keep focus on itself until the person tabs to the field. */
const focusWhenMounted = (input: HTMLInputElement | null) => {
  if (input) window.requestAnimationFrame(() => input.focus());
};

const noopSubscribe = () => () => undefined;
const detectMac = () => /Mac|iPhone|iPad/.test(window.navigator.platform);
const neverMac = () => false;

function PaletteRow({ hit, icon, onChoose }: { hit: PaletteHit; icon: string; onChoose: (hit: PaletteHit) => void }) {
  return (
    <Command.Item textValue={hit.label} onAction={() => onChoose(hit)}>
      <Icon name={icon} size={18} className="shrink-0 text-muted" />
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="truncate">{hit.label}</span>
        {hit.where ? <span className="truncate text-xs text-muted">{hit.where}</span> : null}
      </span>
    </Command.Item>
  );
}

function PaletteMessage({ icon, children, busy }: { icon: string; children: ReactNode; busy?: boolean }) {
  return (
    <div role="status" aria-busy={busy} className="flex min-h-16 flex-col items-center justify-center gap-2 px-4 py-6 text-center text-sm text-muted">
      <Icon name={icon} size={24} />
      {children}
    </div>
  );
}

function EmptyContent({ search }: { search: PanelSearchState }) {
  if (search.status === "idle") return <PaletteMessage icon="solar:magnifer-linear">نام یک صفحه یا تنظیم را بنویسید.</PaletteMessage>;
  if (search.status === "loading") return <PaletteMessage icon="solar:magnifer-linear" busy>در حال جستجو…</PaletteMessage>;
  if (search.status === "error") {
    return (
      <PaletteMessage icon="solar:danger-triangle-linear">
        <span>جستجو انجام نشد؛ دوباره تلاش کنید.</span>
        <Button size="sm" variant="outline" onPress={search.retry}>
          <Icon name="solar:refresh-linear" size={16} />
          تلاش دوباره
        </Button>
      </PaletteMessage>
    );
  }
  return <PaletteMessage icon="solar:magnifer-linear">چیزی پیدا نشد</PaletteMessage>;
}

type PaletteProps = { isOpen: boolean; onOpenChange: (open: boolean) => void };

function CommandPalette({ isOpen, onOpenChange }: PaletteProps) {
  const [input, setInput] = useState("");
  const search = usePanelSearch(input, isOpen);
  // Read when the palette opens, so a choice made in another tab shows up.
  const recents = useMemo(() => (isOpen ? readRecents() : []), [isOpen]);
  // Whatever closed it (Esc, the backdrop, a choice), the next opening starts with an empty field.
  if (!isOpen && input) setInput("");

  const choose = (hit: PaletteHit) => {
    if (!isSameSitePath(hit.href)) return;
    rememberHit(hit);
    onOpenChange(false);
    window.location.assign(hit.href);
  };

  const showRecents = search.status === "idle" && recents.length > 0;

  return (
    <Command>
      <Command.Backdrop isOpen={isOpen} onOpenChange={onOpenChange} variant="blur">
        <Command.Container>
          {/* The server already filtered; the palette must not hide its answers again. */}
          <Command.Dialog aria-label="جستجو در پنل" inputValue={input} onInputChange={setInput} filter={() => true}>
            <Command.InputGroup aria-label="جستجو در پنل">
              <Command.InputGroup.Prefix>
                <Icon name="solar:magnifer-linear" size={20} />
              </Command.InputGroup.Prefix>
              <Command.InputGroup.Input ref={focusWhenMounted} placeholder="جستجوی صفحه یا تنظیم…" maxLength={200} />
              <Command.InputGroup.ClearButton aria-label="پاک کردن" />
            </Command.InputGroup>
            <Command.List aria-label="نتیجه‌ها" renderEmptyState={() => <EmptyContent search={search} />}>
              {showRecents ? (
                <Command.Group heading="اخیر">
                  {recents.map((hit) => (
                    <PaletteRow key={hit.href} hit={hit} icon="solar:history-bold" onChoose={choose} />
                  ))}
                </Command.Group>
              ) : null}
              {search.hits.slice(0, RESULT_LIMIT).map((hit) => (
                <PaletteRow key={`${hit.href}|${hit.label}`} hit={hit} icon="solar:arrow-left-linear" onChoose={choose} />
              ))}
            </Command.List>
          </Command.Dialog>
        </Command.Container>
      </Command.Backdrop>
    </Command>
  );
}

/** The search button for the top bar, with the palette it opens. */
export function PanelSearch() {
  const [isOpen, setOpen] = useState(false);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const isMac = useSyncExternalStore(noopSubscribe, detectMac, neverMac);

  const handleOpenChange = useCallback((open: boolean) => {
    // Focus the button first so closing hands focus back to it, wherever the palette was opened from.
    if (open) buttonRef.current?.focus();
    setOpen(open);
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (!isOpenShortcut(event)) return;
      event.preventDefault();
      handleOpenChange(true);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [handleOpenChange]);

  return (
    <>
      <Tooltip delay={600}>
        <Button
          ref={buttonRef}
          variant="ghost"
          aria-label="جستجو"
          aria-keyshortcuts="Control+K Meta+K"
          className="!size-10 !min-w-10 !p-0 md:!w-52 md:!justify-start md:gap-2 md:!bg-default/60 md:!px-3"
          onPress={() => handleOpenChange(true)}
        >
          <Icon name="solar:magnifer-linear" size={22} />
          <span className="hidden text-sm text-muted md:inline">جستجو…</span>
          <Kbd dir="ltr" className="ms-auto hidden md:inline-flex">
            <Kbd.Content>{isMac ? "⌘K" : "Ctrl K"}</Kbd.Content>
          </Kbd>
        </Button>
        <Tooltip.Content>
          <p>جستجو (Ctrl+K)</p>
        </Tooltip.Content>
      </Tooltip>
      <CommandPalette isOpen={isOpen} onOpenChange={handleOpenChange} />
    </>
  );
}
