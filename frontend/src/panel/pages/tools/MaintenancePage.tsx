"use client";

import { useJson } from "../../core/data";
import { PanelShell } from "../../layout/PanelShell";
import { PageHeader } from "../../ui/Page";
import { Loadable, Notice } from "../../ui/States";
import { BackToTools } from "./BackToTools";
import { StatusBody } from "./StatusLines";
import type { MaintenanceData } from "./types";
import { useBusyRefresh } from "./useBusyRefresh";

export const MAINTENANCE_DATA_PATH = "/api/panel/tools/maintenance";

export function MaintenancePage() {
  const resource = useJson<MaintenanceData>(MAINTENANCE_DATA_PATH);
  useBusyRefresh(resource.data?.busy === true, resource.reload);
  return (
    <PanelShell title="نگهداری سرور">
      <PageHeader icon="solar:server-square-bold" tone="orange" title="نگهداری سرور" description="ربات فروشگاه‌ها، کش‌ها، همگام‌سازی، راه‌اندازی مجدد و تعمیر نصب" actions={<BackToTools />} />
      <Loadable state={resource} rows={4} height="h-16">
        {(data) => (
          <div className="flex flex-col gap-6">
            {data.busy ? <Notice tone="accent">یک ابزار در پس‌زمینه در حال اجراست؛ وضعیت هر ۵ ثانیه به‌روز می‌شود.</Notice> : null}
            <StatusBody groups={data.groups} reload={resource.reload} />
          </div>
        )}
      </Loadable>
    </PanelShell>
  );
}
