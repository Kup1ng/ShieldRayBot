"use client";

import { Button, toast } from "@heroui/react";
import { useState } from "react";

import { confirm } from "../../core/confirm";
import { useJson, useUrlFlash } from "../../core/data";
import { fa, toman } from "../../core/format";
import { PanelShell } from "../../layout/PanelShell";
import { Ltr, RowMenu, StatusChip } from "../../ui/Data";
import { GlassSection, PageHeader } from "../../ui/Page";
import { EmptyBlock, Loadable } from "../../ui/States";
import { myPricePath, PriceDialog } from "./PriceDialog";
import { StandingSummary } from "./StandingSummary";
import { sendJson, toastFailure } from "./termsApi";
import type { MyPriceRow, MyPrices } from "./termsTypes";

const DATA_PATH = "/api/panel/my-prices";
const WALLET_HREF = "/my-subscription/wallet";

/** «۳۰ روز · ۵۰ گیگ», or «نامحدود» when the plan has no volume limit. */
export function planSummary(row: Pick<MyPriceRow, "duration_days" | "data_limit_gb">): string {
  const volume = row.data_limit_gb === null || row.data_limit_gb <= 0 ? "نامحدود" : `${fa(row.data_limit_gb)} گیگ`;
  return `${fa(row.duration_days)} روز · ${volume}`;
}

function Value({ label, children, emphasis = false }: { label: string; children: React.ReactNode; emphasis?: boolean }) {
  return (
    <div className="flex min-w-28 flex-col gap-0.5">
      <span className="text-xs text-muted">{label}</span>
      <span className={`text-sm ${emphasis ? "font-bold text-foreground" : "text-foreground/85"}`}>{children}</span>
    </div>
  );
}

function PriceCard({ row, onEdit, onReset }: { row: MyPriceRow; onEdit: () => void; onReset: () => void }) {
  return (
    <li className="inset-tile flex flex-col gap-3 rounded-lg p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 flex-col gap-0.5">
          <strong className="text-sm text-foreground">{row.name}</strong>
          <span className="text-xs text-muted">{planSummary(row)}</span>
        </div>
        <div className="flex items-center gap-2">
          <Button size="sm" variant="outline" className="!h-10 !rounded-lg" onPress={onEdit}>
            ویرایش قیمت
          </Button>
          {row.is_custom_price ? (
            <RowMenu label={`عملیات ${row.name}`} actions={[{ id: "reset", label: "بازگشت به قیمت مالک", icon: "solar:restart-linear", onAction: onReset }]} />
          ) : null}
        </div>
      </div>
      <div className="flex flex-wrap gap-x-6 gap-y-3">
        <Value label="قیمت مالک">
          <Ltr>{toman(row.owner_price)}</Ltr>
        </Value>
        <Value label="هزینهٔ من">
          <Ltr>{toman(row.my_cost)}</Ltr>
        </Value>
        <Value label="قیمت فروش من" emphasis>
          <Ltr>{toman(row.sale_price)}</Ltr>
        </Value>
        <div className="flex items-end">
          <StatusChip color={row.is_custom_price ? "accent" : "default"}>{row.is_custom_price ? "قیمت من" : "برابر قیمت مالک"}</StatusChip>
        </div>
      </div>
    </li>
  );
}

function PlansList({ rows, reload }: { rows: MyPriceRow[]; reload: () => void }) {
  const [editing, setEditing] = useState<MyPriceRow | null>(null);

  const reset = async (row: MyPriceRow) => {
    const ok = await confirm(`بازگشت «${row.name}» به قیمت مالک؟`, {
      description: `قیمت فروش از ${toman(row.sale_price)} به قیمت مالک (${toman(row.owner_price)}) برمی‌گردد و از همین لحظه برای مشتری‌ها اعمال می‌شود.`,
      confirmLabel: "بازگشت به قیمت مالک",
    });
    if (!ok) return;
    const result = await sendJson("PUT", myPricePath(row.plan_id), { sale_price: null });
    if (result.ok) toast.success("قیمت به قیمت مالک برگشت");
    else toastFailure(result);
    reload();
  };

  return (
    <GlassSection title="قیمت پلن‌ها" description="قیمت فروش به مشتری و هزینه‌ای که از کیف پول شما کم می‌شود">
      {rows.length ? (
        <ul aria-label="قیمت پلن‌ها" className="flex flex-col gap-3">
          {rows.map((row) => (
            <PriceCard key={row.plan_id} row={row} onEdit={() => setEditing(row)} onReset={() => void reset(row)} />
          ))}
        </ul>
      ) : (
        <EmptyBlock icon="solar:box-linear" title="پلنی برای فروش در دسترس نیست" description="مالک هنوز پلنی برای فروش شما انتخاب نکرده است." />
      )}
      <PriceDialog row={editing} onClose={() => setEditing(null)} onDone={reload} />
    </GlassSection>
  );
}

function Content({ data, reload }: { data: MyPrices; reload: () => void }) {
  return (
    <>
      <PageHeader icon="solar:tag-price-bold" tone="orange" title="قیمت‌های من" description="قیمت فروش پلن‌ها به مشتری‌های فروشگاه شما" />
      <div className="flex flex-col gap-6">
        <GlassSection title="خرید و تخفیف شما" description="هزینهٔ هر فروش از کیف پول شما کم می‌شود.">
          <StandingSummary standing={data.standing} walletBalance={data.wallet_balance} walletHref={WALLET_HREF} />
        </GlassSection>
        <PlansList rows={data.plans} reload={reload} />
      </div>
    </>
  );
}

export function MyPricesPage() {
  useUrlFlash();
  const state = useJson<MyPrices>(DATA_PATH);
  return (
    <PanelShell title="قیمت‌های من">
      <Loadable state={state} rows={4} height="h-28">
        {(data) => <Content data={data} reload={state.reload} />}
      </Loadable>
    </PanelShell>
  );
}
