"use client";

/** «کانال‌ها»: the owner's (/channels) and a shop's (/shop-channels) channel page, one component for both. */

import { useState } from "react";

import { followLocation } from "../../../core/actions";
import { useJson } from "../../../core/data";
import { PanelShell } from "../../../layout/PanelShell";
import { Ltr, RowMenu, type MenuAction } from "../../../ui/Data";
import { GlassSection, PageHeader } from "../../../ui/Page";
import { EmptyBlock, Loadable, LoadingBlock } from "../../../ui/States";
import type { ButtonRow } from "../../messageButtons/types";
import { panelPath } from "../../home/format";
import { AttachDialog } from "./AttachDialog";
import { ChannelTable } from "./ChannelTable";
import { listDataPath } from "./channels";
import { PostHistory } from "./PostHistory";
import { PublishForm } from "./PublishForm";
import type { ChannelsData } from "./types";
import { useChannelFlash, useChannelRoute } from "./useChannelRoute";

function pageMenu(data: ChannelsData, openAttach: () => void): MenuAction[] {
  const actions: MenuAction[] = [{ id: "attach", label: "دکمه برای پست موجود", icon: "solar:link-round-linear", onAction: openAttach }];
  const groupMessage = panelPath(data.group_message_href);
  if (groupMessage) actions.push({ id: "group", label: "پیام گروهی", icon: "solar:chat-round-dots-linear", onAction: () => followLocation(groupMessage) });
  return actions;
}

function NoChannels({ botUsername }: { botUsername: string }) {
  return (
    <EmptyBlock icon="solar:plain-2-bold" title="هنوز کانالی متصل نیست">
      <p className="max-w-md text-sm text-muted">
        ربات{botUsername ? <> <Ltr>@{botUsername}</Ltr></> : ""} را در کانال ادمین کنید و از بخش «کانال‌ها»ی ربات کانال را اضافه کنید؛ بعد اینجا ظاهر می‌شود.
      </p>
    </EmptyBlock>
  );
}

function Body({ data, reload }: { data: ChannelsData; reload: () => void }) {
  const [rows, setRows] = useState<ButtonRow[]>([]);
  return (
    <div className="flex flex-col gap-6">
      <GlassSection title="کانال‌های متصل" description={data.channels.length ? undefined : "کانال را از داخل ربات متصل کنید."}>
        {data.channels.length ? (
          <ChannelTable rows={data.channels} modes={data.mode_options} pagePath={data.page_path} reload={reload} empty="کانالی نیست" />
        ) : (
          <NoChannels botUsername={data.bot_username} />
        )}
      </GlassSection>
      {data.channels.length ? <PublishForm data={data} rows={rows} onRowsChange={setRows} /> : null}
      <PostHistory rows={data.history} pagePath={data.page_path} reload={reload} />
    </div>
  );
}

export function ChannelsPage() {
  const route = useChannelRoute();
  const resource = useJson<ChannelsData>(route ? listDataPath(route.base) : null);
  const [attachOpen, setAttachOpen] = useState(false);
  useChannelFlash();
  const data = resource.data;
  return (
    <PanelShell title="کانال‌ها">
      <PageHeader
        icon="solar:plain-2-bold"
        tone="blue"
        title="کانال‌ها"
        description="پست با دکمه در کانال‌های متصل و آمار هر پست"
        actions={data ? <RowMenu label="گزینه‌های بیشتر کانال‌ها" actions={pageMenu(data, () => setAttachOpen(true))} /> : null}
      />
      {!route ? <LoadingBlock rows={4} /> : <Loadable state={resource} rows={4}>{(loaded) => <Body data={loaded} reload={resource.reload} />}</Loadable>}
      {data ? <AttachDialog open={attachOpen} onClose={() => setAttachOpen(false)} data={data} /> : null}
    </PanelShell>
  );
}
