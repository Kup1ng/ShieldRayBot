"use client";

import { Button, toast } from "@heroui/react";
import { useEffect, useState } from "react";

import { Icon } from "@/icons/Icon";

import { useJson, useQuery } from "../../core/data";
import { ErrorBlock, LoadingBlock } from "../../ui/States";
import { safeMessage } from "../../core/api";
import { usePanelSession } from "../../core/session";
import { PanelShell } from "../../layout/PanelShell";
import { PageHeader } from "../../ui/Page";
import { AutomationTab } from "./AutomationTab";
import { CancellationsTab } from "./CancellationsTab";
import { CHART_QUERY_KEYS } from "./chartsFilters";
import { ChartsTab } from "./ChartsTab";
import { DeliveryTab } from "./DeliveryTab";
import { ReceiptDialog } from "./Dialogs";
import { FinanceTabStrip } from "./FinanceTabStrip";
import { OrdersTab } from "./OrdersTab";
import { PaymentsTab } from "./PaymentsTab";
import { ReportsTab } from "./ReportsTab";
import { pickTab } from "./pickTab";
import { SettingsDialog } from "./SettingsDialog";
import type { FinanceOverview, FinanceTab } from "./types";

const SETTINGS_TABS = new Set(["payment", "cleanup", "purge"]);
// Query keys that belong to one tab; they are dropped when the tab changes.
const TAB_KEYS: readonly string[] = ["q", "page", "before", "after", "period", ...CHART_QUERY_KEYS];
// Messages the server's redirects leave in the address; shown once as a toast, then removed.
const FLASH_KEYS = ["ok", "err", "error", "msg", "saved"] as const;

function useAddressFlash(ready: boolean) {
  const query = useQuery();
  useEffect(() => {
    if (!ready) return;
    const params = new URLSearchParams(window.location.search);
    const error = safeMessage(params.get("err") || params.get("error"), "");
    const ok = safeMessage(params.get("ok") || params.get("msg"), "") || (params.get("saved") === "1" ? "ذخیره شد." : "");
    if (!error && !ok && !FLASH_KEYS.some((key) => params.has(key))) return;
    if (error) toast.danger(error);
    else if (ok) toast.success(ok);
    query.set(Object.fromEntries(FLASH_KEYS.map((key) => [key, null])), { replace: true });
    // The address is read once when the page is ready; later changes come from this page itself.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready]);
}

function Content({ overview }: { overview: FinanceOverview }) {
  const query = useQuery();
  const { session } = usePanelSession();
  const [receipt, setReceipt] = useState<{ id: number; count: number } | null>(null);
  const openReceipt = (id: number, count: number) => setReceipt({ id, count });
  const tab = pickTab(query.get("tab"), overview.tabs);
  const settings = query.get("settings");
  const settingsOpen = overview.can_settings && SETTINGS_TABS.has(settings);
  useAddressFlash(true);

  const goTab = (next: FinanceTab) => query.set({ tab: next, ...Object.fromEntries(TAB_KEYS.map((key) => [key, null])) });

  return (
    <>
      <PageHeader
        icon="solar:wallet-money-bold"
        tone="green"
        title="مدیریت مالی"
        description="گزارش فروش، سفارش‌ها، پرداخت‌ها، تحویل ناموفق و درخواست‌های لغو"
        actions={
          overview.can_settings ? (
            <Button variant="outline" onPress={() => query.set({ settings: "payment" })}>
              <Icon name="solar:settings-linear" size={20} />
              تنظیمات
            </Button>
          ) : null
        }
      />
      <FinanceTabStrip tabs={overview.tabs} selected={tab} cancelAlert={Boolean(session.alerts.cancellations)} onSelect={goTab} />
      {tab === "reports" ? <ReportsTab goTab={goTab} /> : null}
      {tab === "charts" ? <ChartsTab /> : null}
      {tab === "orders" ? <OrdersTab onReceipt={openReceipt} /> : null}
      {tab === "payments" ? <PaymentsTab onReceipt={openReceipt} /> : null}
      {tab === "delivery" ? <DeliveryTab /> : null}
      {tab === "cancellations" ? <CancellationsTab /> : null}
      {tab === "automation" ? <AutomationTab onGoDelivery={() => goTab("delivery")} /> : null}
      <ReceiptDialog paymentId={receipt?.id ?? null} count={receipt?.count ?? 0} onClose={() => setReceipt(null)} />
      <SettingsDialog
        open={settingsOpen}
        tab={settings}
        onTabChange={(next) => query.set({ settings: next }, { replace: true })}
        onClose={() => query.set({ settings: null })}
      />
    </>
  );
}

export function FinancePage() {
  const overview = useJson<FinanceOverview>("/api/panel/finance");
  return (
    <PanelShell title="مدیریت مالی">
      {overview.data ? <Content overview={overview.data} /> : overview.status === "error" ? <ErrorBlock message={overview.message} onRetry={overview.reload} /> : <LoadingBlock rows={6} />}
    </PanelShell>
  );
}
