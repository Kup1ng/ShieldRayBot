"use client";

import type { TileTone } from "@/components/ui/IconTile";

import { useJson, useUrlFlash } from "../../core/data";
import { PanelShell } from "../../layout/PanelShell";
import { GlassSection, PageHeader } from "../../ui/Page";
import { SettingsLinkRow } from "../../ui/SettingsRow";
import { EmptyBlock, Loadable } from "../../ui/States";
import { sitePath } from "../marketing/MarketingHubPage";
import type { ToolsData } from "./types";

export const TOOLS_DATA_PATH = "/api/panel/tools";
/** One tone per section by position, so the groups of the list are told apart at a glance. */
const SECTION_TONES: TileTone[] = ["blue", "orange", "teal", "purple"];

export function ToolsList({ data }: { data: ToolsData }) {
  const sections = data.sections.map((section) => ({ ...section, rows: section.rows.filter((row) => sitePath(row.href)) })).filter((section) => section.rows.length);
  if (!sections.length) return <EmptyBlock icon="solar:settings-linear" title="ابزاری برای نمایش نیست" description="دسترسی شما به هیچ ابزاری باز نیست." />;
  return (
    <div className="flex flex-col gap-6">
      {sections.map((section, index) => (
        <section key={section.label} aria-label={section.label} className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold text-muted">{section.label}</h3>
          <GlassSection>
            <ul className="grid grid-cols-1 gap-2 lg:grid-cols-2">
              {section.rows.map((row) => (
                <li key={row.key}>
                  <SettingsLinkRow href={row.href} icon={row.icon} tone={SECTION_TONES[index % SECTION_TONES.length]} title={row.label} summary={row.description} />
                </li>
              ))}
            </ul>
          </GlassSection>
        </section>
      ))}
    </div>
  );
}

export function ToolsPage() {
  useUrlFlash();
  const resource = useJson<ToolsData>(TOOLS_DATA_PATH);
  return (
    <PanelShell title="ابزار و پاکسازی">
      <PageHeader icon="solar:settings-bold" title="ابزار و پاکسازی" description="پاکسازی، کاربران تست و نگهداری، هر کدام که دسترسی‌اش را دارید" />
      <Loadable state={resource} rows={3} height="h-16">
        {(data) => <ToolsList data={data} />}
      </Loadable>
    </PanelShell>
  );
}
