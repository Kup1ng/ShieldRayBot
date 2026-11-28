"use client";

import { Tabs } from "@heroui/react";
import { useState, type ReactNode } from "react";

import { useJson, useQuery, useUrlFlash } from "../../core/data";
import { PanelShell } from "../../layout/PanelShell";
import { PageHeader } from "../../ui/Page";
import { ErrorBlock, LoadingBlock } from "../../ui/States";
import { SubNavLayout, type SubNavItem } from "../../ui/SubNav";
import { SYSTEM_TAB_VIEWS } from "../system";
import { AppearanceTab } from "./AppearanceTab";
import { BotTab } from "./BotTab";
import { ColorsTab } from "./ColorsTab";
import { DailyReportTab } from "./DailyReportTab";
import { GenericTab } from "./GenericTab";
import { LinksTab } from "./LinksTab";
import { MenuTab } from "./MenuTab";
import { MiniappTab } from "./MiniappTab";
import { NotificationsTab } from "./NotificationsTab";
import { PANEL_TAB_KEYS, PanelTabs } from "./PanelTabs";
import type { AppearanceExtra, BotExtra, ColorsExtra, DailyReportExtra, LinksExtra, MenuExtra, MiniappExtra, NotificationsExtra, SettingsArea, SettingsNav, TabData } from "./types";

const DEFAULT_TAB = "welcome";
const CUSTOMER_LIST_TAB = "customer";
// The page header of each settings area; the area itself comes from the server with the tab.
const AREA_HEADERS: Record<SettingsArea["key"], { title: string; description: string }> = {
  bot: { title: "تنظیمات ربات", description: "متن‌ها، دکمه‌ها، منو، رنگ‌ها، مینی‌اپ و اتصال ربات تلگرام" },
  customer: { title: "مشتری و سرویس", description: "لینک‌های سریع، محدودیت‌ها، تحویل سرویس و سرویس‌های مشتری" },
};

/** Counts up whenever the server sent a new answer, so a tab's form starts over from what was saved. */
function useVersion(value: unknown): number {
  const [state, setState] = useState({ seen: value, version: 0 });
  if (state.seen !== value) setState({ seen: value, version: state.version + 1 });
  return state.version;
}

/** The group tabs; a group with several pages shows them as the vertical menu beside the content (see BotSettings). */
function BotGroupTabs({ nav, label, onSelect }: { nav: SettingsNav; label: string; onSelect: (key: string, href: string | null) => void }) {
  const group = nav.groups.find((item) => item.is_active) ?? nav.groups[0];
  if (!group) return null;
  return (
    <div className="mb-6 overflow-x-auto">
      <Tabs
        selectedKey={group.key}
        onSelectionChange={(key) => {
          const next = nav.groups.find((item) => item.key === String(key));
          if (next && next.tabs[0]) onSelect(next.tabs[0].key, next.tabs[0].href);
        }}
      >
        <Tabs.ListContainer>
          <Tabs.List aria-label={`بخش‌های ${label}`}>
            {nav.groups.map((item) => (
              <Tabs.Tab key={item.key} id={item.key}>
                {item.label}
                <Tabs.Indicator />
              </Tabs.Tab>
            ))}
          </Tabs.List>
        </Tabs.ListContainer>
      </Tabs>
    </div>
  );
}

/** The pages of the active group, as links; a page that lives elsewhere keeps its own address. */
function groupSubItems(nav: SettingsNav): { label: string; items: SubNavItem[]; hrefs: Map<string, string | null> } {
  const group = nav.groups.find((item) => item.is_active) ?? nav.groups[0];
  const tabs = group?.tabs ?? [];
  return {
    label: group?.label ?? "",
    items: tabs.map((item) => ({ key: item.key, label: item.label, href: item.href ?? `/settings?tab=${encodeURIComponent(item.key)}` })),
    hrefs: new Map(tabs.map((item) => [item.key, item.href])),
  };
}

function BotTabView({ data, reload }: { data: TabData; reload: () => void }) {
  switch (data.tab) {
    case "appearance":
      return <AppearanceTab data={data as TabData<AppearanceExtra>} reload={reload} />;
    case "colors":
      return <ColorsTab data={data as TabData<ColorsExtra>} reload={reload} />;
    case "menu":
      return <MenuTab data={data as TabData<MenuExtra>} reload={reload} />;
    case "miniapp":
      return <MiniappTab data={data as TabData<MiniappExtra>} reload={reload} />;
    case "links":
      return <LinksTab data={data as TabData<LinksExtra>} reload={reload} />;
    case "notifications":
      return <NotificationsTab data={data as TabData<NotificationsExtra>} reload={reload} />;
    case "daily_report":
      return <DailyReportTab data={data as TabData<DailyReportExtra>} reload={reload} />;
    case "bot":
      return <BotTab data={data as TabData<BotExtra>} reload={reload} />;
    default:
      return <GenericTab data={data} reload={reload} />;
  }
}

function Frame({ title, description, children }: { title: string; description: string; children: ReactNode }) {
  return (
    <>
      <PageHeader icon="solar:settings-bold" tone="purple" title={title} description={description} />
      {children}
    </>
  );
}

function PanelSettings({ tab, goTab }: { tab: string; goTab: (tab: string) => void }) {
  const View = SYSTEM_TAB_VIEWS[tab];
  return (
    <Frame title="تنظیمات وب پنل" description="دامنه، بکاپ، ظاهر و برند، آپدیت و اتصال پنل">
      <PanelTabs active={tab} onTab={goTab} />
      {View ? <View key={tab} /> : <LoadingBlock rows={4} />}
    </Frame>
  );
}

function BotSettings({ tab, goTab }: { tab: string; goTab: (tab: string, href: string | null) => void }) {
  const resource = useJson<TabData>(`/api/panel/settings?tab=${encodeURIComponent(tab)}`, { keepPrevious: true });
  const version = useVersion(resource.data);
  const data = resource.data;
  const sub = data ? groupSubItems(data.nav) : null;
  // Until the first answer the address tells the area only for its list; every other tab starts in the bot area.
  const header = AREA_HEADERS[data?.area.key ?? (tab === CUSTOMER_LIST_TAB ? "customer" : "bot")];
  return (
    <Frame title={header.title} description={header.description}>
      {data ? <BotGroupTabs nav={data.nav} label={header.title} onSelect={goTab} /> : null}
      <SubNavLayout label={sub?.label ?? "صفحه‌های تنظیمات"} items={sub?.items ?? []} active={data?.tab ?? tab} onSelect={(item) => goTab(item.key, sub?.hrefs.get(item.key) ?? null)}>
        {resource.status === "error" ? (
          <div className="mb-4">
            <ErrorBlock message={resource.message} onRetry={resource.reload} />
          </div>
        ) : null}
        {data ? (
          <div aria-busy={resource.status === "loading"} className={resource.status === "loading" && data.tab !== tab ? "opacity-60" : ""}>
            <BotTabView key={`${data.tab}-${version}`} data={data} reload={resource.reload} />
          </div>
        ) : resource.status === "loading" ? (
          <LoadingBlock rows={6} />
        ) : null}
      </SubNavLayout>
    </Frame>
  );
}

function SettingsFrame() {
  useUrlFlash();
  const query = useQuery();
  const tab = query.get("tab") || DEFAULT_TAB;
  const goBot = (key: string, href: string | null) => {
    if (href) window.location.assign(href);
    else query.set({ tab: key });
  };
  if (PANEL_TAB_KEYS.has(tab)) return <PanelSettings tab={tab} goTab={(next) => query.set({ tab: next })} />;
  return <BotSettings tab={tab} goTab={goBot} />;
}

export function SettingsPage() {
  return (
    <PanelShell title="تنظیمات">
      <SettingsFrame />
    </PanelShell>
  );
}
