"use client";

/** One channel: the bot's rights, how its buttons behave, the automatic buttons and this channel's own posts. */

import { Button } from "@heroui/react";
import { useEffect, useState, type FormEvent } from "react";

import { Icon } from "@/icons/Icon";

import { run } from "../../../core/actions";
import { useJson } from "../../../core/data";
import { formatDateTime } from "../../../core/format";
import { PanelShell } from "../../../layout/PanelShell";
import { Ltr, RowMenu, StatusChip, type MenuAction } from "../../../ui/Data";
import { SelectInput, SubmitButton, SwitchInput } from "../../../ui/Fields";
import { GlassSection, PageHeader } from "../../../ui/Page";
import { ErrorBlock, Loadable, LoadingBlock, Notice } from "../../../ui/States";
import { ButtonEditor } from "../../messageButtons/ButtonEditor";
import { rowsFromPreset } from "../../messageButtons/buttonRows";
import type { ButtonRow } from "../../messageButtons/types";
import { AUTO_ANCHOR, buildAutoForm, CHANNEL_CHIP, channelDataPath, leaveWith, safeWebUrl } from "./channels";
import { PostHistory } from "./PostHistory";
import type { ChannelDetailData, ChannelRow, ModeOption } from "./types";
import { useChannelFlash, useChannelRoute } from "./useChannelRoute";

type SectionProps = { data: ChannelDetailData; reload: () => void };

function StatusSection({ data, reload }: SectionProps) {
  const { channel } = data;
  const [pending, setPending] = useState(false);
  const link = safeWebUrl(channel.url);
  const recheck = async () => {
    setPending(true);
    try {
      await run(`${data.page_path}/${channel.id}/recheck`, {}, { refresh: reload });
    } finally {
      setPending(false);
    }
  };
  return (
    <GlassSection
      title="وضعیت کانال"
      description="دسترسی ربات در کانال؛ «بررسی دوباره» آن را از تلگرام می‌خواند و کانال منتظر تأیید را فعال می‌کند."
      actions={
        <Button size="sm" variant="outline" className="!h-10 !rounded-lg" isPending={pending} onPress={() => void recheck()}>
          <Icon name="solar:refresh-linear" size={18} />
          بررسی دوباره
        </Button>
      }
    >
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <StatusChip color={CHANNEL_CHIP[channel.status] ?? "default"}>{channel.status_label}</StatusChip>
        <StatusChip color={channel.can_post ? "success" : "danger"}>{channel.can_post ? "می‌تواند پست بگذارد" : "اجازهٔ انتشار ندارد"}</StatusChip>
        <StatusChip color={channel.can_edit ? "success" : "warning"}>{channel.can_edit ? "می‌تواند دکمه‌ها را عوض کند" : "اجازهٔ ویرایش ندارد"}</StatusChip>
        {channel.username ? (
          <span className="text-muted">
            {link ? (
              <a href={link} target="_blank" rel="noopener noreferrer" className="hover:underline">
                <Ltr>@{channel.username}</Ltr>
              </a>
            ) : (
              <Ltr>@{channel.username}</Ltr>
            )}
          </span>
        ) : null}
        <span className="text-xs text-muted">آخرین بررسی: <Ltr>{formatDateTime(channel.checked_at)}</Ltr></span>
      </div>
      {channel.status === "pending" ? <Notice tone="warning">این کانال منتظر تأیید است؛ با «بررسی دوباره» فعال می‌شود.</Notice> : null}
    </GlassSection>
  );
}

function ModeCard({ channel, modes, pagePath, reload }: { channel: ChannelRow; modes: readonly ModeOption[]; pagePath: string; reload: () => void }) {
  const [mode, setMode] = useState<string>(channel.button_mode);
  const [pending, setPending] = useState(false);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setPending(true);
    try {
      await run(`${pagePath}/${channel.id}/mode`, { button_mode: mode }, { refresh: reload });
    } finally {
      setPending(false);
    }
  };
  return (
    <GlassSection title="حالت دکمه‌ها" description="برای پست‌های بعدی اعمال می‌شود؛ پست‌های قبلی همان‌طور می‌مانند.">
      <form className="flex flex-col gap-4" onSubmit={(event) => void submit(event)} aria-label="حالت دکمه‌ها">
        <SelectInput label="حالت دکمه‌ها" value={mode} onChange={setMode} options={modes.map((item) => ({ id: item.value, label: item.label }))} help={modes.find((item) => item.value === mode)?.hint} />
        <div>
          <Button type="submit" variant="outline" className="!h-10 !rounded-lg" isPending={pending} isDisabled={mode === channel.button_mode}>
            ذخیرهٔ حالت
          </Button>
        </div>
      </form>
    </GlassSection>
  );
}

/** The automatic buttons: put under every post that appears in the channel while the switch is on. */
function AutoCard({ data, reload }: SectionProps) {
  const { channel } = data;
  const [enabled, setEnabled] = useState(channel.auto_enabled);
  const [rows, setRows] = useState<ButtonRow[]>(() => rowsFromPreset({ id: 0, name: "", buttons: data.auto_buttons }, data.button_max));
  const [pending, setPending] = useState(false);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setPending(true);
    try {
      await run(`${data.page_path}/${channel.id}/auto`, buildAutoForm(enabled, rows), { refresh: reload });
    } finally {
      setPending(false);
    }
  };
  return (
    <div id={AUTO_ANCHOR} className="scroll-mt-24">
      <GlassSection title="دکمهٔ خودکار" description="ربات این دکمه‌ها را زیر هر پستی که در کانال می‌آید می‌گذارد. با خاموش کردن، دکمه‌های ذخیره‌شده برای بعد می‌مانند.">
        <form className="flex flex-col gap-4" onSubmit={(event) => void submit(event)} aria-label="دکمهٔ خودکار">
          <SwitchInput label="دکمهٔ خودکار روشن باشد" checked={enabled} onChange={setEnabled} />
          <ButtonEditor data={data} rows={rows} onChange={setRows} />
          <div>
            <SubmitButton pending={pending} isDisabled={enabled && rows.length === 0}>
              ذخیرهٔ دکمهٔ خودکار
            </SubmitButton>
          </div>
        </form>
      </GlassSection>
    </div>
  );
}

function headerMenu(data: ChannelDetailData): MenuAction[] {
  const { channel } = data;
  return [
    {
      id: "remove",
      label: "حذف کانال",
      icon: "solar:trash-bin-trash-linear",
      danger: true,
      onAction: () =>
        void run(`${data.page_path}/${channel.id}/remove`, {}, {
          ask: { title: "حذف کانال", text: "کانال از ShieldRay حذف می‌شود و ربات از آن خارج می‌شود. پست‌های کانال همان‌طور می‌مانند.", confirmLabel: "حذف کانال", tone: "danger" },
        }).then(leaveWith),
    },
  ];
}

function Body({ data, reload }: SectionProps) {
  // The page arrives empty, so the browser cannot scroll to the address's #anchor itself.
  useEffect(() => {
    const target = window.location.hash ? document.getElementById(window.location.hash.slice(1)) : null;
    target?.scrollIntoView({ block: "start" });
  }, []);
  return (
    <div className="flex flex-col gap-6">
      <StatusSection data={data} reload={reload} />
      <ModeCard key={data.channel.button_mode} channel={data.channel} modes={data.mode_options} pagePath={data.page_path} reload={reload} />
      <AutoCard key={JSON.stringify(data.auto_buttons) + String(data.channel.auto_enabled)} data={data} reload={reload} />
      <PostHistory rows={data.history} pagePath={data.page_path} reload={reload} showChannel={false} title="پست‌های این کانال" />
    </div>
  );
}

export function ChannelDetailPage() {
  const route = useChannelRoute();
  const id = route?.channelId ?? null;
  const resource = useJson<ChannelDetailData>(route && id ? channelDataPath(route.base, id) : null);
  useChannelFlash();
  const data = resource.data;
  const back = (
    <Button variant="outline" className="!h-12 !rounded-lg" onPress={() => window.location.assign(route?.base ?? "/")}>
      <Icon name="solar:arrow-right-linear" size={20} />
      بازگشت
    </Button>
  );
  return (
    <PanelShell title="کانال">
      <PageHeader
        icon="solar:plain-2-bold"
        tone="blue"
        title={data?.channel.title || "کانال"}
        description="تنظیم دکمه‌ها و پست‌های این کانال"
        actions={
          <>
            {data ? <RowMenu label="گزینه‌های بیشتر کانال" actions={headerMenu(data)} /> : null}
            {back}
          </>
        }
      />
      {!route ? (
        <LoadingBlock rows={4} />
      ) : id === null ? (
        <ErrorBlock message="نشانی این صفحه کانال معتبری را نشان نمی‌دهد." />
      ) : (
        <Loadable state={resource} rows={5}>
          {(loaded) => <Body data={loaded} reload={resource.reload} />}
        </Loadable>
      )}
    </PanelShell>
  );
}
