"use client";

import type { TileTone } from "@/components/ui/IconTile";

import { useJson, useUrlFlash } from "../../core/data";
import { PanelShell } from "../../layout/PanelShell";
import { GlassSection, PageHeader } from "../../ui/Page";
import { SettingsLinkRow } from "../../ui/SettingsRow";
import { EmptyBlock, Loadable } from "../../ui/States";
import type { MarketingHub } from "./types";

export const HUB_PATH = "/api/panel/marketing/hub";
/** One tone per group of the area, so a group reads the same wherever it shows. */
const GROUP_TONES: Record<string, TileTone> = { club: "purple", offers: "orange", messages: "blue", trials: "green", funnel: "teal" };

/** A same-site path (the server sends only the panel's own pages); anything else is not linked. */
export function sitePath(href: string): string {
  return href.startsWith("/") && !href.startsWith("//") && !/[\u0000-\u001f\u007f\\]/.test(href) ? href : "";
}

export function MarketingHub({ hub }: { hub: MarketingHub }) {
  const groups = hub.groups.filter((group) => group.rows.some((row) => sitePath(row.href)));
  if (!groups.length) return <EmptyBlock icon="solar:gift-linear" title="بخشی برای نمایش نیست" description="دسترسی شما به هیچ بخش بازاریابی باز نیست." />;
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      {groups.map((group) => (
        <GlassSection key={group.key} title={group.label}>
          <ul className="flex flex-col gap-2">
            {group.rows
              .filter((row) => sitePath(row.href))
              .map((row) => (
                <li key={row.href}>
                  <SettingsLinkRow href={row.href} icon={row.icon} tone={GROUP_TONES[group.key] ?? "purple"} title={row.label} summary={row.description} />
                </li>
              ))}
          </ul>
        </GlassSection>
      ))}
    </div>
  );
}

function MarketingHubBody() {
  useUrlFlash();
  const resource = useJson<MarketingHub>(HUB_PATH);
  return (
    <Loadable state={resource} rows={3} height="h-16">
      {(hub) => <MarketingHub hub={hub} />}
    </Loadable>
  );
}

export function MarketingHubPage() {
  return (
    <PanelShell title="بازاریابی">
      <PageHeader icon="solar:gift-bold" title="بازاریابی" description="باشگاه مشتریان، تخفیف‌ها، پیام‌ها و کمپین‌ها در یک‌جا" />
      <MarketingHubBody />
    </PanelShell>
  );
}
