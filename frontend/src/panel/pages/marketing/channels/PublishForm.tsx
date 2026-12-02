"use client";

/** «پست جدید»: the text, photo or video, buttons and send time of one channel post, with the Telegram preview beside it. */

import { useState, type FormEvent } from "react";

import { Icon } from "@/icons/Icon";

import { run } from "../../../core/actions";
import { fa } from "../../../core/format";
import { SelectInput, SubmitButton, TextAreaInput } from "../../../ui/Fields";
import { GlassSection } from "../../../ui/Page";
import { Notice } from "../../../ui/States";
import { PREVIEW_LAYOUT } from "../../../settings-ui/TelegramPreview";
import { ButtonEditor } from "../../messageButtons/ButtonEditor";
import { MessagePreview } from "../../messageButtons/MessagePreview";
import type { ButtonRow } from "../../messageButtons/types";
import { newRequestKey } from "../groupMessage/compose";
import { MediaSection } from "../groupMessage/MediaSection";
import { initialSchedule, isScheduleReady, ScheduleSection, type ScheduleDraft } from "../groupMessage/ScheduleSection";
import { buildPublishForm, isPostable, leaveWith, POST_TEXT_MAX } from "./channels";
import type { ChannelsData } from "./types";

/** The text limit: a photo or video turns the text into a caption with the shorter limit. */
export function postTextLimit(captionMax: number, media: File | null): number {
  return media ? captionMax : POST_TEXT_MAX;
}

export function PublishForm({ data, rows, onRowsChange }: { data: ChannelsData; rows: ButtonRow[]; onRowsChange: (rows: ButtonRow[]) => void }) {
  const targets = data.channels.filter(isPostable);
  const [channelId, setChannelId] = useState(() => String(targets[0]?.id ?? ""));
  const [text, setText] = useState("");
  const [media, setMedia] = useState<File | null>(null);
  const [schedule, setSchedule] = useState<ScheduleDraft>(() => initialSchedule(data.send_days));
  const [pending, setPending] = useState(false);
  // The token stays the same after a refused or lost post, so posting again can never publish twice.
  const [token, setToken] = useState(data.request_token);

  const chosen = targets.find((channel) => String(channel.id) === channelId);
  const limit = postTextLimit(data.caption_max, media);
  const canSend = !pending && Boolean(chosen) && (text.trim().length > 0 || media !== null) && isScheduleReady(schedule);

  const send = async (event: FormEvent) => {
    event.preventDefault();
    if (!canSend || !chosen) return;
    setPending(true);
    try {
      const form = buildPublishForm({ channelId, text, token, rows, media, schedule: schedule.enabled ? schedule : null });
      const result = await run(`${data.page_path}/publish`, form, {
        ask: {
          title: schedule.enabled ? "زمان‌بندی پست" : "انتشار پست",
          text: `پست ${schedule.enabled ? "در زمان انتخاب‌شده" : "همین حالا"} در کانال «${chosen.title}» منتشر می‌شود. پست منتشرشده را فقط از خود تلگرام می‌توان پاک کرد.`,
          confirmLabel: schedule.enabled ? "زمان‌بندی" : "انتشار",
          tone: "warning",
        },
      });
      if (result?.ok) {
        setToken(newRequestKey());
        leaveWith(result);
      }
    } finally {
      setPending(false);
    }
  };

  return (
    <div className={PREVIEW_LAYOUT}>
      <form className="flex min-w-0 flex-col gap-6" onSubmit={(event) => void send(event)} aria-label="پست جدید در کانال">
        <GlassSection title="کانال و متن" description="پست را ربات منتشر می‌کند؛ ربات باید در کانال ادمین باشد.">
          <SelectInput
            label="کانال"
            value={channelId}
            onChange={setChannelId}
            options={targets.map((channel) => ({ id: String(channel.id), label: channel.title || String(channel.id) }))}
            placeholder="کانالی برای انتشار نیست"
            disabled={targets.length === 0}
          />
          <TextAreaInput
            label="متن پست (HTML ساده تلگرام مجاز است)"
            value={text}
            onChange={setText}
            rows={8}
            maxLength={limit}
            placeholder="متن پست…"
            help={
              <>
                <bdi className="num">{fa(text.length)}</bdi> از <bdi className="num">{fa(limit)}</bdi> نویسه
              </>
            }
          />
          {data.premium_emoji_note ? <Notice tone="accent">{data.premium_emoji_note}</Notice> : null}
        </GlassSection>
        <MediaSection file={media} onChange={setMedia} />
        <GlassSection title="دکمه‌ها (اختیاری)" description={`تا ${fa(data.button_max)} دکمه زیر پست.`}>
          <ButtonEditor data={data} rows={rows} onChange={onRowsChange} />
        </GlassSection>
        <ScheduleSection draft={schedule} days={data.send_days} onChange={setSchedule} />
        <div>
          <SubmitButton pending={pending} isDisabled={!canSend}>
            <Icon name="solar:plain-bold" size={20} />
            {schedule.enabled ? "زمان‌بندی پست" : "انتشار پست"}
          </SubmitButton>
        </div>
      </form>
      <MessagePreview text={text} rows={rows} data={data} />
    </div>
  );
}
