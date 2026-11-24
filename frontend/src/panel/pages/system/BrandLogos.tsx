"use client";

import { Button } from "@heroui/react";
import { useEffect, useMemo } from "react";

import { FilePicker } from "./FilePicker";

export const LOGO_ACCEPT = "image/png,image/jpeg,image/webp,.png,.jpg,.jpeg,.webp";
export const LOGO_TOO_LARGE = "حجم لوگو حداکثر ۲ مگابایت باشد.";
const LOGO_LIMITS = "PNG، JPG یا WebP — حداکثر ۲ مگابایت. لوگو در قاب مربع ۴۰ پیکسلی هدر، بدون برش نمایش داده می‌شود؛ پس‌زمینهٔ شفاف توصیه می‌شود.";
const DARK_FALLBACK = "بدون لوگوی حالت تاریک، همان لوگوی حالت روشن در حالت تاریک هم نمایش داده می‌شود.";

type Tone = "light" | "dark";

/** Each tile keeps the colour of the theme its logo is for, whatever theme the panel is in. */
const TONES: Record<Tone, { title: string; remove: string; preview: string; tile: string }> = {
  light: { title: "لوگوی حالت روشن", remove: "حذف لوگوی حالت روشن", preview: "پیش‌نمایش در حالت روشن", tile: "bg-white" },
  dark: { title: "لوگوی حالت تاریک", remove: "حذف لوگوی حالت تاریک", preview: "پیش‌نمایش در حالت تاریک", tile: "bg-zinc-900" },
};

export type LogoSlot = {
  file: File | null;
  onFile: (file: File | null) => void;
  /** The logo as saved or inherited; shown on the tile while no file is picked. */
  currentUrl: string;
  /** This scope saved a logo of its own, so it can be removed. */
  hasOwn: boolean;
  /** What the shown logo is when the scope has none of its own. */
  inheritedNote: string;
  /** A removal that waits for the save button (the shop form). */
  removing?: boolean;
  onRemove: () => void;
  disabled?: boolean;
  /** Change it to reset the file chooser after a save. */
  pickerKey?: number;
};

export function useObjectUrl(file: File | null): string | null {
  const url = useMemo(() => (file ? URL.createObjectURL(file) : null), [file]);
  useEffect(() => () => (url ? URL.revokeObjectURL(url) : undefined), [url]);
  return url;
}

function LogoSlotField({ tone, slot }: { tone: Tone; slot: LogoSlot }) {
  const copy = TONES[tone];
  const draft = useObjectUrl(slot.file);
  const note = slot.removing ? "لوگو با ذخیره حذف می‌شود." : slot.inheritedNote;
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <div role="img" aria-label={copy.preview} className={`flex h-24 items-center justify-center rounded-lg border border-border ${copy.tile}`}>
        <img src={draft ?? slot.currentUrl} alt="" width={56} height={56} className="size-14 object-contain" />
      </div>
      <FilePicker key={slot.pickerKey} label={copy.title} accept={LOGO_ACCEPT} file={slot.file} onFile={slot.onFile} disabled={slot.disabled} />
      {slot.hasOwn && !slot.removing ? (
        <div>
          <Button variant="danger-soft" size="sm" onPress={slot.onRemove} isDisabled={slot.disabled}>
            {copy.remove}
          </Button>
        </div>
      ) : (
        <p className="text-xs text-muted">{note}</p>
      )}
    </div>
  );
}

/** The two logo uploads of a brand: light mode and dark mode, side by side on a desktop and stacked on a phone. */
export function BrandLogoUploads({ light, dark }: { light: LogoSlot; dark: LogoSlot }) {
  return (
    <div className="flex flex-col gap-2">
      <div className="grid gap-4 sm:grid-cols-2">
        <LogoSlotField tone="light" slot={light} />
        <LogoSlotField tone="dark" slot={dark} />
      </div>
      <p className="text-xs text-muted">{LOGO_LIMITS}</p>
      <p className="text-xs text-muted">{DARK_FALLBACK}</p>
    </div>
  );
}
