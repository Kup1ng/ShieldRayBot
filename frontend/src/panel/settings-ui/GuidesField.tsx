"use client";

import { Button } from "@heroui/react";
import { useMemo, useState, type ReactNode } from "react";

import { Icon } from "@/icons/Icon";

import { SelectInput, SwitchInput, TextAreaInput, TextInput } from "../ui/Fields";
import { GuideMediaEditor } from "./GuideMediaEditor";
import { blankGuide, GUIDE_LINK_SLOTS, parseGuides, serializeGuides, type GuideLink, type GuideRow } from "./logic";
import type { GuidesExtra, StyleOption } from "./types";

const AUDIENCES = [
  { id: "user", label: "کاربران" },
  { id: "reseller", label: "نمایندگان" },
];
/** Telegram's four button colors; a page whose payload carries its own list passes it instead. */
export const DEFAULT_STYLE_OPTIONS: StyleOption[] = [
  { value: "", label: "سفید", tone: "default" },
  { value: "primary", label: "آبی", tone: "primary" },
  { value: "success", label: "سبز", tone: "success" },
  { value: "danger", label: "قرمز", tone: "danger" },
];

function LinkRows({ links, onChange }: { links: GuideLink[]; onChange: (links: GuideLink[]) => void }) {
  const rows = links.length ? links : [{ label: "", url: "" }];
  const patch = (index: number, change: Partial<GuideLink>) => onChange(rows.map((row, i) => (i === index ? { ...row, ...change } : row)));
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="text-sm font-medium text-foreground">لینک ویدیو (یوتیوب یا تلگرام، اختیاری)</legend>
      {rows.map((row, index) => (
        <div key={index} className="flex items-end gap-2">
          <div className="grid min-w-0 flex-1 gap-3 sm:grid-cols-2">
            <TextInput label="متن دکمه" value={row.label} onChange={(label) => patch(index, { label })} maxLength={48} placeholder="▶️ دیدن ویدیو" />
            <TextInput label="لینک" value={row.url} onChange={(url) => patch(index, { url })} maxLength={512} ltr placeholder="https://youtu.be/…" />
          </div>
          <Button isIconOnly size="sm" variant="ghost" aria-label="حذف این لینک" onPress={() => onChange(rows.length > 1 ? rows.filter((_, i) => i !== index) : [])}>
            <Icon name="solar:close-circle-linear" size={20} />
          </Button>
        </div>
      ))}
      {rows.length < GUIDE_LINK_SLOTS ? (
        <div>
          <Button size="sm" variant="outline" onPress={() => onChange([...rows, { label: "", url: "" }])}>
            <Icon name="solar:add-circle-linear" size={18} />
            افزودن لینک
          </Button>
        </div>
      ) : null}
    </fieldset>
  );
}

function GuideCard({ guide, styles, onChange, onRemove, media }: { guide: GuideRow; styles: Array<{ id: string; label: string }>; onChange: (change: Partial<GuideRow>) => void; onRemove: () => void; media: ReactNode }) {
  return (
    <div className="inset-tile flex flex-col gap-4 rounded-lg p-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <TextInput label="عنوان دکمه" value={guide.title} onChange={(title) => onChange({ title })} maxLength={64} placeholder="مثلاً V2Box" />
        <SelectInput label="مخاطب" value={guide.audience} options={AUDIENCES} onChange={(audience) => onChange({ audience: audience === "reseller" ? "reseller" : "user" })} />
        <TextInput label="ترتیب" type="number" value={guide.sort} onChange={(sort) => onChange({ sort })} />
        <SelectInput label="رنگ دکمه" value={guide.style} options={styles} onChange={(style) => onChange({ style })} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <SwitchInput label="فعال" checked={guide.enabled} onChange={(enabled) => onChange({ enabled })} />
        <SwitchInput label="دکمه لینک اشتراک" checked={guide.deep_link} onChange={(deep_link) => onChange({ deep_link })} />
      </div>
      <TextAreaInput label="متن آموزش" rows={4} value={guide.body} onChange={(body) => onChange({ body })} />
      <LinkRows links={guide.links} onChange={(links) => onChange({ links })} />
      {media}
      <div>
        <Button size="sm" variant="danger-soft" onPress={onRemove}>
          <Icon name="solar:trash-bin-minimalistic-linear" size={18} />
          حذف آموزش
        </Button>
      </div>
    </div>
  );
}

/**
 * The connection guides editor; the form carries the guides as the JSON the handler stores. The
 * image tutorial (photo steps) and the video tutorials attach only to guides the server already
 * holds and exist only where the page sends `guides` (their endpoint and current files).
 */
export function GuidesField({
  label,
  help,
  value,
  onChange,
  guides,
  styleOptions = DEFAULT_STYLE_OPTIONS,
}: {
  label: string;
  help?: string;
  value: string;
  onChange: (value: string) => void;
  guides?: GuidesExtra;
  styleOptions?: StyleOption[];
}) {
  const [rows, setRows] = useState<GuideRow[]>(() => {
    const parsed = parseGuides(value);
    return parsed.length ? parsed : [blankGuide()];
  });
  const [media, setMedia] = useState(guides?.media ?? {});
  // `value` is the saved one while the field mounts; a save re-mounts the form from the server's data.
  const [savedIds] = useState(() => new Set(parseGuides(value).map((guide) => guide.id)));
  const styles = useMemo(() => styleOptions.map((option) => ({ id: option.value, label: option.label })), [styleOptions]);
  const commit = (next: GuideRow[]) => {
    setRows(next);
    onChange(serializeGuides(next));
  };
  return (
    <fieldset className="flex min-w-0 flex-col gap-3">
      <legend className="text-sm font-medium text-foreground">{label}</legend>
      {help ? <p className="text-xs text-muted">{help}</p> : null}
      {rows.map((guide, index) => (
        <GuideCard
          key={guide.id}
          guide={guide}
          styles={styles}
          onChange={(change) => commit(rows.map((row, i) => (i === index ? { ...row, ...change } : row)))}
          onRemove={() => commit(rows.length > 1 ? rows.filter((_, i) => i !== index) : [blankGuide()])}
          media={
            guides ? (
              <GuideMediaEditor
                guideId={guide.id}
                base={guides.media_base}
                items={media[guide.id] ?? []}
                saved={savedIds.has(guide.id)}
                onItems={(items) => setMedia((prev) => ({ ...prev, [guide.id]: items }))}
              />
            ) : null
          }
        />
      ))}
      <div>
        <Button size="sm" variant="outline" onPress={() => commit([...rows, blankGuide(rows.length)])}>
          <Icon name="solar:add-circle-linear" size={18} />
          افزودن آموزش
        </Button>
      </div>
    </fieldset>
  );
}
