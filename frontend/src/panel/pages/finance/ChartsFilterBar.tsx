"use client";

/** The filter bar of the finance charts tab: the range, the shop (Owner only), plan, category, method, status and customer. */

import { Button, Description, Label, SearchField } from "@heroui/react";
import { Segment } from "@heroui-pro/react";
import { useEffect, useRef, useState } from "react";

import { LatinSearchField } from "@/components/ui/DigitFields";
import { SearchClear, SearchGlyph } from "@/components/ui/Glyphs";
import { Icon } from "@/icons/Icon";

import { useJson, type Resource } from "../../core/data";
import { fa } from "../../core/format";
import { FormGrid, SelectInput, type Option } from "../../ui/Fields";
import { GlassSection } from "../../ui/Page";
import type { ChartOption, ChartsOverview, CustomerLookup } from "./chartsTypes";
import { activeFilters, clearedFilters, CUSTOMER_DEBOUNCE_MS, useDebouncedValue, type ChartFilters } from "./chartsFilters";

export type FilterPatch = Record<string, string | null>;

const RANGE_LABELS: Record<number, string> = { 7: "۷ روز", 30: "۳۰ روز", 90: "۹۰ روز", 180: "۶ ماه", 365: "یک سال" };
const CUSTOMER_MAX = 64;

function rangeLabel(days: number): string {
  return RANGE_LABELS[days] ?? `${fa(days)} روز`;
}

function withAll(label: string, options: ChartOption[]): Option[] {
  return [{ id: "", label }, ...options];
}

function customerHint(committed: string, lookup: Resource<CustomerLookup>): string {
  if (!committed) return "آیدی عددی یا یوزرنیم تلگرام مشتری";
  if (lookup.status === "error") return "جستجوی مشتری انجام نشد.";
  if (lookup.status === "loading" || !lookup.data) return "در حال جستجو…";
  if (lookup.data.found) return `مشتری: ${lookup.data.name ?? ""}`;
  return lookup.data.valid ? "مشتری‌ای با این مشخصات در این فروشگاه پیدا نشد." : "آیدی عددی یا یوزرنیم معتبر وارد کنید.";
}

/** The customer box: typing waits for a pause before the charts reload, and the line under it says who was found. */
function CustomerField({ committed, onCommit }: { committed: string; onCommit: (value: string) => void }) {
  const [text, setText] = useState(committed);
  const [seen, setSeen] = useState(committed);
  // The address can change under us (back button, «پاک کردن»): follow it.
  if (seen !== committed) {
    setSeen(committed);
    setText(committed);
  }
  const settled = useDebouncedValue(text.trim(), CUSTOMER_DEBOUNCE_MS);
  const lastSettled = useRef(settled);
  useEffect(() => {
    // Only a pause in typing commits; an address change alone must not write the old text back.
    if (settled === lastSettled.current) return;
    lastSettled.current = settled;
    if (settled !== committed) onCommit(settled);
  }, [settled, committed, onCommit]);
  const lookup = useJson<CustomerLookup>(committed ? `/api/panel/finance/charts/customer?customer=${encodeURIComponent(committed)}` : null);
  return (
    <LatinSearchField value={text} onChange={setText} className="min-w-0">
      <Label>مشتری</Label>
      <SearchField.Group>
        <SearchGlyph />
        <SearchField.Input placeholder="۱۲۳۴۵۶۷ یا @username" maxLength={CUSTOMER_MAX} dir={text ? "ltr" : undefined} className="text-start" autoComplete="off" />
        <SearchClear />
      </SearchField.Group>
      <Description>{customerHint(committed, lookup)}</Description>
    </LatinSearchField>
  );
}

export function ChartsFilterBar({ overview, filters, onChange }: { overview: ChartsOverview; filters: ChartFilters; onChange: (patch: FilterPatch) => void }) {
  const range = filters.range || String(overview.default_range);
  const active = activeFilters(filters).length;
  const pick = (key: keyof ChartFilters) => (value: string) => onChange({ [key]: value || null });
  return (
    <GlassSection
      title="فیلترها"
      description="بازه و فیلترها روی همهٔ نمودارهای این صفحه اعمال می‌شوند."
      actions={
        active ? (
          <Button variant="ghost" onPress={() => onChange(clearedFilters())}>
            <Icon name="solar:restart-linear" size={20} />
            پاک کردن فیلترها ({fa(active)})
          </Button>
        ) : null
      }
    >
      <div className="overflow-x-auto">
        <Segment size="sm" selectedKey={range} onSelectionChange={(key) => onChange({ range: String(key) === String(overview.default_range) ? null : String(key) })} aria-label="بازهٔ زمانی">
          {overview.ranges.map((days) => (
            <Segment.Item key={days} id={String(days)}>
              {rangeLabel(days)}
            </Segment.Item>
          ))}
        </Segment>
      </div>
      <FormGrid cols={3}>
        {overview.owner_view ? (
          <SelectInput label="فروشگاه" value={filters.shop} onChange={pick("shop")} options={[{ id: "", label: "همه فروشگاه‌ها" }, { id: "platform", label: "فروشگاه اصلی" }, ...overview.shops]} />
        ) : null}
        <SelectInput label="پلن" value={filters.plan} onChange={pick("plan")} options={withAll("همه پلن‌ها", overview.plans)} />
        <SelectInput label="دسته" value={filters.cat} onChange={pick("cat")} options={withAll("همه دسته‌ها", overview.categories)} />
        <SelectInput label="روش پرداخت" value={filters.method} onChange={pick("method")} options={withAll("همه روش‌ها", overview.methods)} />
        <SelectInput
          label="وضعیت سفارش"
          value={filters.status}
          onChange={pick("status")}
          options={withAll("پیش‌فرض", overview.statuses)}
          help="بدون وضعیت، مبلغ‌ها و رتبه‌ها فقط فروش موفق را می‌شمارند."
        />
        <CustomerField committed={filters.customer} onCommit={(value) => onChange({ customer: value || null })} />
      </FormGrid>
    </GlassSection>
  );
}
