"use client";

import { Button } from "@heroui/react";

import { Icon } from "@/icons/Icon";

import { useJson } from "../../core/data";
import { PanelShell } from "../../layout/PanelShell";
import { PageHeader } from "../../ui/Page";
import { Loadable } from "../../ui/States";
import { BackToTools } from "./BackToTools";
import { StatusBody } from "./StatusLines";
import type { HealthData } from "./types";

export const HEALTH_DATA_PATH = "/api/panel/tools/health";

export function SystemHealthPage() {
  const resource = useJson<HealthData>(HEALTH_DATA_PATH);
  return (
    <PanelShell title="سلامت سیستم">
      <PageHeader
        icon="solar:heart-pulse-bold"
        tone="green"
        title="سلامت سیستم"
        description="وضعیت پایگاه داده، دیسک، پاسارگارد، ربات، بکاپ و کارهای پس‌زمینه"
        actions={
          <>
            <BackToTools />
            <Button variant="ghost" className="!h-12 !rounded-lg" onPress={resource.reload}>
              <Icon name="solar:refresh-linear" size={20} />
              تازه‌سازی
            </Button>
          </>
        }
      />
      <Loadable state={resource} rows={4} height="h-16">
        {(data) => <StatusBody groups={data.groups} reload={resource.reload} />}
      </Loadable>
    </PanelShell>
  );
}
