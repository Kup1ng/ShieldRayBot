"use client";

import { Label, Radio, RadioGroup, toast } from "@heroui/react";
import { useState } from "react";

import { run, usePending } from "../../core/actions";
import { fa } from "../../core/format";
import { usePanelSession } from "../../core/session";
import { FormGrid, SubmitButton, TextInput } from "../../ui/Fields";
import { GlassSection } from "../../ui/Page";
import { BrandLogoUploads, LOGO_TOO_LARGE, useObjectUrl } from "./BrandLogos";
import type { PwaPayload } from "./types";

const SAVE_URL = "/panel-brand";
const DEFAULT_COLOR_KEY = "__default__";

type Brand = PwaPayload["brand"];
type Fields = Record<string, string | boolean | File>;

/** The header as it will look, in the panel's current theme, with the draft name, logos and colour. */
function BrandPreview({ name, logoUrl, darkLogoUrl, swatch }: { name: string; logoUrl: string; darkLogoUrl: string; swatch: string }) {
  return (
    <div className="inset-tile flex items-center gap-3 rounded-lg p-3" aria-hidden="true">
      <img src={logoUrl} alt="" width={40} height={40} className="size-10 rounded-lg object-contain dark:hidden" />
      <img src={darkLogoUrl} alt="" width={40} height={40} className="hidden size-10 rounded-lg object-contain dark:block" />
      <span className="flex min-w-0 flex-1 flex-col">
        <strong dir="auto" className="truncate text-sm">
          {name}
        </strong>
        <small className="text-xs text-muted">پیش‌نمایش هدر</small>
      </span>
      <span className="shrink-0 rounded-full px-3 py-1 text-xs font-medium whitespace-nowrap text-white" style={{ backgroundColor: swatch }}>
        تب فعال
      </span>
    </div>
  );
}

/** Name, the two logos and accent of the Owner's own web-panel brand; posts the existing `/panel-brand` form. */
export function BrandCard({ brand, onSaved }: { brand: Brand; onSaved: () => void }) {
  const { refresh } = usePanelSession();
  const [name, setName] = useState(brand.name);
  const [color, setColor] = useState(brand.color || DEFAULT_COLOR_KEY);
  const [logo, setLogo] = useState<File | null>(null);
  const [darkLogo, setDarkLogo] = useState<File | null>(null);
  const [pickerKey, setPickerKey] = useState(0);
  const { pending, track } = usePending();
  const draftLogo = useObjectUrl(logo);
  const draftDarkLogo = useObjectUrl(darkLogo);

  // Without a dark logo of its own the header shows the light one in dark mode too, draft included.
  const headerDarkLogo = draftDarkLogo ?? (brand.has_own_logo_dark ? brand.effective_logo_url_dark : (draftLogo ?? brand.effective_logo_url_dark));
  const swatch = brand.presets.find((preset) => preset.key === color)?.swatch ?? brand.default_color.swatch;
  const after = () => {
    onSaved();
    void refresh();
  };
  const textFields = (): Fields => ({ panel_brand_name: name, panel_brand_color: color === DEFAULT_COLOR_KEY ? "" : color });

  const save = () =>
    track(async () => {
      if ((logo && logo.size > brand.logo_max_bytes) || (darkLogo && darkLogo.size > brand.logo_max_bytes)) {
        toast.danger(LOGO_TOO_LARGE);
        return;
      }
      const fields: Fields = { ...textFields(), ...(logo ? { panel_brand_logo: logo } : {}), ...(darkLogo ? { panel_brand_logo_dark: darkLogo } : {}) };
      const result = await run(SAVE_URL, fields, { success: "برند پنل ذخیره شد", refresh: after });
      if (result?.ok) {
        setLogo(null);
        setDarkLogo(null);
        setPickerKey((n) => n + 1);
      }
    });

  const removeLogo = (flag: "panel_brand_logo_clear" | "panel_brand_logo_dark_clear", text: string) =>
    track(async () => {
      await run(SAVE_URL, { ...textFields(), [flag]: true }, {
        ask: { title: "لوگوی سفارشی حذف شود؟", text, confirmLabel: "حذف", tone: "danger" },
        success: "لوگو حذف شد",
        refresh: after,
      });
    });

  const colors = [{ key: DEFAULT_COLOR_KEY, label: brand.default_color.label, swatch: brand.default_color.swatch }, ...brand.presets];
  return (
    <GlassSection
      title="برند وب‌پنل"
      description="نام و لوگو بالای وب‌پنل و رنگ برند در تب‌ها و هایلایت‌ها نمایش داده می‌شود؛ لوگو برای حالت روشن و تاریک جدا تنظیم می‌شود. فروشگاه‌هایی که برند خودشان را نگذاشته‌اند هم همین را می‌بینند."
    >
      <form
        className="flex flex-col gap-5"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <BrandPreview
          name={name || brand.fallback_name}
          logoUrl={draftLogo ?? brand.effective_logo_url}
          darkLogoUrl={headerDarkLogo}
          swatch={swatch}
        />
        <TextInput label="نام برند" value={name} onChange={setName} maxLength={brand.name_max} placeholder={brand.fallback_name} help={`حداکثر ${fa(brand.name_max)} کاراکتر — خالی = ${brand.fallback_name}`} />
        <BrandLogoUploads
          light={{
            file: logo,
            onFile: setLogo,
            currentUrl: brand.effective_logo_url,
            hasOwn: brand.has_own_logo,
            inheritedNote: "لوگوی پیش‌فرض نمایش داده می‌شود",
            onRemove: () => void removeLogo("panel_brand_logo_clear", "لوگوی پیش‌فرض دوباره نمایش داده می‌شود."),
            disabled: pending,
            pickerKey,
          }}
          dark={{
            file: darkLogo,
            onFile: setDarkLogo,
            currentUrl: brand.effective_logo_url_dark,
            hasOwn: brand.has_own_logo_dark,
            inheritedNote: brand.has_own_logo ? "لوگوی حالت روشن در حالت تاریک هم نمایش داده می‌شود" : "لوگوی پیش‌فرض نمایش داده می‌شود",
            onRemove: () => void removeLogo("panel_brand_logo_dark_clear", "در حالت تاریک دوباره لوگوی حالت روشن نمایش داده می‌شود."),
            disabled: pending,
            pickerKey,
          }}
        />
        <RadioGroup value={color} onChange={setColor} orientation="horizontal" name="panel_brand_color" className="flex flex-wrap gap-x-5 gap-y-3">
          <Label className="w-full">رنگ برند</Label>
          {colors.map((option) => (
            <Radio key={option.key} value={option.key}>
              <Radio.Content>
                <Radio.Control>
                  <Radio.Indicator />
                </Radio.Control>
                <span className="flex items-center gap-2 text-sm">
                  <span aria-hidden="true" className="size-4 rounded-full" style={{ backgroundColor: option.swatch }} />
                  {option.label}
                </span>
              </Radio.Content>
            </Radio>
          ))}
        </RadioGroup>
        <p className="text-xs text-muted">فقط رنگ برند عوض می‌شود؛ رنگ‌های موفق، خطا و هشدار ثابت می‌مانند.</p>
        <div className="flex justify-end">
          <SubmitButton pending={pending}>ذخیره برند</SubmitButton>
        </div>
      </form>
    </GlassSection>
  );
}
