"use client";

/** «پیام گروهی»: one composer and history for the owner (/broadcast) and for a shop (/shop-broadcast). */

import { useState } from "react";

import { followLocation } from "../../../core/actions";
import { useJson, useUrlFlash } from "../../../core/data";
import { PanelShell } from "../../../layout/PanelShell";
import { RowMenu, type MenuAction } from "../../../ui/Data";
import { PageHeader } from "../../../ui/Page";
import { Loadable } from "../../../ui/States";
import { panelPath } from "../../home/format";
import { ButtonPresetsModal } from "../../messageButtons/ButtonPresetsModal";
import type { ButtonRow } from "../../messageButtons/types";
import { GroupMessageComposer } from "./GroupMessageComposer";
import { GroupMessageHistory } from "./GroupMessageHistory";
import type { GroupMessageData } from "./types";

export const OWNER_DATA_PATH = "/api/panel/broadcast";
export const SHOP_DATA_PATH = "/api/panel/shop-broadcast";

function pageMenu(data: GroupMessageData, openPresets: () => void): MenuAction[] {
  const actions: MenuAction[] = [{ id: "presets", label: "قالب‌های دکمه", icon: "solar:layers-linear", onAction: openPresets }];
  if (data.campaigns_href) actions.push({ id: "campaigns", label: "کمپین‌ها", icon: "solar:target-bold", onAction: () => followLocation(data.campaigns_href) });
  const channels = panelPath(data.channels_href);
  if (channels) actions.push({ id: "channels", label: "کانال‌ها", icon: "solar:plain-2-bold", onAction: () => followLocation(channels) });
  return actions;
}

export function GroupMessagePage({ dataPath }: { dataPath: string }) {
  const resource = useJson<GroupMessageData>(dataPath);
  useUrlFlash();
  // The buttons live here, above the data, so the «قالب‌های دکمه» dialog opened from the header sees what is being edited.
  const [rows, setRows] = useState<ButtonRow[]>([]);
  const [presetsOpen, setPresetsOpen] = useState(false);
  const data = resource.data;
  return (
    <PanelShell title="پیام گروهی">
      <PageHeader
        icon="solar:chat-round-dots-bold"
        title="پیام گروهی"
        description="ارسال پیام به مخاطبان انتخابی ربات و پیگیری وضعیت ارسال‌ها"
        actions={data ? <RowMenu label="گزینه‌های بیشتر پیام گروهی" actions={pageMenu(data, () => setPresetsOpen(true))} /> : null}
      />
      <Loadable state={resource} rows={4}>
        {(loaded) => (
          <div className="flex flex-col gap-6">
            <GroupMessageComposer data={loaded} rows={rows} onRowsChange={setRows} reload={resource.reload} />
            <GroupMessageHistory rows={loaded.history} pagePath={loaded.page_path} selectable={loaded.is_platform} reload={resource.reload} />
          </div>
        )}
      </Loadable>
      {data ? <ButtonPresetsModal open={presetsOpen} onClose={() => setPresetsOpen(false)} data={data} rows={rows} reload={resource.reload} /> : null}
    </PanelShell>
  );
}
