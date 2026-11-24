"use client";

import { Tabs } from "@heroui/react";

import type { FinanceTab } from "./types";

const TAB_LABELS: Record<FinanceTab, string> = {
  reports: "گزارشات",
  charts: "نمودارها",
  orders: "سفارشات",
  payments: "پرداخت‌ها",
  delivery: "تحویل ناموفق",
  cancellations: "درخواست‌های لغو",
  automation: "تمدید خودکار",
};

/** The «مالی» tab strip of the finance page. */
export function FinanceTabStrip({ tabs, selected, cancelAlert, onSelect }: { tabs: FinanceTab[]; selected: FinanceTab; cancelAlert: boolean; onSelect: (tab: FinanceTab) => void }) {
  return (
    <div className="mb-4 overflow-x-auto">
      <Tabs selectedKey={selected} onSelectionChange={(key) => onSelect(String(key) as FinanceTab)}>
        <Tabs.ListContainer>
          <Tabs.List aria-label="مدیریت مالی">
            {tabs.map((id) => (
              <Tabs.Tab key={id} id={id}>
                <span className="flex items-center gap-1.5">
                  {TAB_LABELS[id]}
                  {id === "cancellations" && cancelAlert ? <span role="img" aria-label="درخواست لغو در انتظار" className="inline-block size-2 rounded-full bg-danger" /> : null}
                </span>
                <Tabs.Indicator />
              </Tabs.Tab>
            ))}
          </Tabs.List>
        </Tabs.ListContainer>
      </Tabs>
    </div>
  );
}
