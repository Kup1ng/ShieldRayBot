"use client";

import { useState, type ReactNode } from "react";

import { useJson, useQuery, useUrlFlash } from "../../core/data";
import { PanelShell } from "../../layout/PanelShell";
import { EntryApprovalRequests } from "../../settings-ui/EntryApprovalRequests";
import { PageHeader } from "../../ui/Page";
import { Loadable } from "../../ui/States";
import { SubNavLayout, type SubNavItem } from "../../ui/SubNav";
import { ShopSettingsForm } from "./settings/ShopSettingsForm";
import { AppearanceTab, DailyReportTab, NotificationsTab } from "./tabs/AlertTabs";
import { BotTab, BrandTab, LinksTab, type TabProps } from "./tabs/ConnectTabs";
import { ColorsTab, MenuTab, MiniappTab } from "./tabs/ShopTabs";
import type { GuidesExtra, NavGroup, ShopSettings } from "./types";

const DEFAULT_TAB = "welcome";

const OWN_PAGE = "/shop-settings";
const CUSTOMER_LIST_TAB = "customer";
const BOT_AREA: ShopSettings["area"] = { key: "bot", title: "تنظیمات فروشگاه", href: OWN_PAGE };
const CUSTOMER_AREA: ShopSettings["area"] = { key: "customer", title: "مشتری و سرویس", href: `${OWN_PAGE}?tab=${CUSTOMER_LIST_TAB}` };
const AREA_DESCRIPTIONS: Record<ShopSettings["area"]["key"], string> = {
  bot: "متن‌ها، دکمه‌ها، ظاهر و اتصال ربات فروشگاه شما",
  customer: "لینک‌های سریع، محدودیت‌ها، تحویل سرویس و سرویس‌های مشتری فروشگاه شما",
};

/**
 * The grouped menu: the groups are the pill on top; the pages of the chosen group are the vertical menu
 * beside the content. A page of this screen switches in place, one with its own page is a link.
 */
function SettingsNav({ groups, tab, label, onTab, children }: { groups: NavGroup[]; tab: string; label: string; onTab: (key: string) => void; children: ReactNode }) {
  const [chosen, setChosen] = useState<string | null>(null);
  const activeGroup = groups.find((group) => group.tabs.some((item) => item.key === tab)) ?? groups[0];
  const current = groups.find((group) => group.key === chosen) ?? activeGroup;
  const open = (item: SubNavItem) => {
    if (item.href.startsWith(OWN_PAGE)) {
      setChosen(null);
      onTab(item.key);
    } else {
      window.location.assign(item.href);
    }
  };
  return (
    <>
      <nav aria-label={`بخش‌های ${label}`} className="mb-6 flex gap-1 overflow-x-auto rounded-xl border border-border bg-surface/70 p-1">
        {groups.map((group) => (
          <button
            key={group.key}
            type="button"
            aria-pressed={group === current}
            onClick={() => setChosen(group.key)}
            className={`shrink-0 rounded-lg px-4 py-2 text-sm font-medium whitespace-nowrap outline-none focus-visible:ring-2 focus-visible:ring-focus ${group === current ? "bg-accent text-accent-foreground" : "text-foreground/75 hover:bg-surface-secondary"}`}
          >
            {group.label}
          </button>
        ))}
      </nav>
      <SubNavLayout label={`صفحه‌های ${label}`} items={current?.tabs ?? []} active={tab} onSelect={open}>
        {children}
      </SubNavLayout>
    </>
  );
}

/** A generic settings form, with the live Telegram preview beside it on the tabs that have one. */
function GenericTab({ data, reload }: TabProps) {
  return (
    <ShopSettingsForm
      tab={data.tab}
      sections={data.sections}
      action={`/shop-settings?tab=${encodeURIComponent(data.tab)}`}
      reload={reload}
      shopTitle={data.shop_title}
      styleOptions={data.style_options}
      guides={data.tab === "guides" ? (data.extra as GuidesExtra) : undefined}
      reset={data.reset}
      chatPreview={data.preview}
      before={data.tab === "limits" ? <EntryApprovalRequests /> : undefined}
    />
  );
}

function TabBody({ data, reload }: TabProps) {
  // A new tab (or a reload after saving) restarts its form from the server's values.
  const key = `${data.tab}:${JSON.stringify(data.sections.map((s) => s.fields.map((f) => f.value)))}:${JSON.stringify(data.extra)}`;
  const props = { data, reload };
  switch (data.tab) {
    case "bot":
      return <BotTab key={key} {...props} />;
    case "brand":
      return <BrandTab key={key} {...props} />;
    case "miniapp":
      return <MiniappTab key={key} {...props} />;
    case "menu":
      return <MenuTab key={key} {...props} />;
    case "colors":
      return <ColorsTab key={key} {...props} />;
    case "links":
      return <LinksTab key={key} {...props} />;
    case "appearance":
      return <AppearanceTab key={key} {...props} />;
    case "notifications":
      return <NotificationsTab key={key} {...props} />;
    case "daily_report":
      return <DailyReportTab key={key} {...props} />;
    default:
      return <GenericTab key={key} {...props} />;
  }
}

function Content() {
  const query = useQuery();
  useUrlFlash();
  const tab = query.get("tab") || DEFAULT_TAB;
  const state = useJson<ShopSettings>(`/api/panel/shop-settings?tab=${encodeURIComponent(tab)}`, { keepPrevious: true });
  // Until the first answer the address tells the area only for its list; every other tab starts in the bot area.
  const header = state.data?.area ?? (tab === CUSTOMER_LIST_TAB ? CUSTOMER_AREA : BOT_AREA);
  return (
    <>
      <PageHeader icon="solar:settings-linear" tone="purple" title={header.title} description={AREA_DESCRIPTIONS[header.key]} />
      <Loadable state={state} rows={6}>
        {(data) => (
          <>
            <SettingsNav groups={data.nav} tab={data.tab} label={data.area.title} onTab={(key) => query.set({ tab: key })}>
              <TabBody data={data} reload={state.reload} />
            </SettingsNav>
          </>
        )}
      </Loadable>
    </>
  );
}

export function ShopSettingsPage() {
  return (
    <PanelShell title="تنظیمات فروشگاه">
      <Content />
    </PanelShell>
  );
}
