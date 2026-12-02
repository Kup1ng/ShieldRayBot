"use client";

/** The group-message form: audience, text, buttons and the send, with the Telegram preview beside it. */

import { Button, toast } from "@heroui/react";
import { useState, type FormEvent } from "react";

import { Icon } from "@/icons/Icon";

import { run } from "../../../core/actions";
import { fa } from "../../../core/format";
import { SubmitButton, SwitchInput, TextAreaInput } from "../../../ui/Fields";
import { GlassSection } from "../../../ui/Page";
import { PREVIEW_LAYOUT } from "../../../settings-ui/TelegramPreview";
import { ButtonEditor } from "../../messageButtons/ButtonEditor";
import { MessagePreview } from "../../messageButtons/MessagePreview";
import type { ButtonRow } from "../../messageButtons/types";
import { AudiencePicker } from "./AudiencePicker";
import { audienceParams, initialAudience, reachCount } from "./audience";
import { buildSendForm, buildTestForm, newRequestKey, textLimit } from "./compose";
import { MediaSection } from "./MediaSection";
import { initialSchedule, isScheduleReady, ScheduleSection, type ScheduleDraft } from "./ScheduleSection";
import { postTestSend } from "./testSend";
import type { AudienceDraft, GroupMessageData } from "./types";
import { useAudienceCount } from "./useAudienceCount";

type ComposerProps = {
  data: GroupMessageData;
  rows: ButtonRow[];
  onRowsChange: (rows: ButtonRow[]) => void;
  reload: () => void;
};

export function GroupMessageComposer({ data, rows, onRowsChange, reload }: ComposerProps) {
  const [audience, setAudience] = useState<AudienceDraft>(() => initialAudience(data.segment_groups));
  const [text, setText] = useState("");
  const [media, setMedia] = useState<File | null>(null);
  const [share, setShare] = useState(false);
  const [schedule, setSchedule] = useState<ScheduleDraft>(() => initialSchedule(data.send_days));
  const [pending, setPending] = useState(false);
  const [testing, setTesting] = useState(false);
  // The key stays the same after a refused or lost send, so sending again can never queue the message twice;
  // an accepted send takes a new one.
  const [token, setToken] = useState(data.request_token);
  const { state: count, retry } = useAudienceCount(data.page_path, audienceParams(audience, data).toString());

  const reach = count.status === "ready" ? reachCount(count.count, data.recipient_limit) : null;
  const limit = textLimit(data, media);
  const hasMessage = text.trim().length > 0;
  const canSend = !pending && hasMessage && isScheduleReady(schedule) && reach !== null && reach > 0;

  const sendTest = async () => {
    setTesting(true);
    try {
      const result = await postTestSend(data.page_path, buildTestForm({ text, rows, media, share }));
      if (result.ok) toast.success(result.message);
      else toast.danger(result.message);
    } finally {
      setTesting(false);
    }
  };

  const send = async (event: FormEvent) => {
    event.preventDefault();
    if (!canSend || count.status !== "ready" || reach === null) return;
    setPending(true);
    try {
      const result = await run(data.page_path, buildSendForm({ text, token, audience, rows, media, share, schedule: schedule.enabled ? schedule : null }, data), {
        ask: {
          title: "ارسال پیام گروهی",
          text: `پیام برای ${fa(reach)} نفر در صف ارسال قرار می‌گیرد${count.label ? ` (${count.label})` : ""}. پیام‌های فرستاده‌شده برنمی‌گردند.`,
          confirmLabel: "ارسال",
          tone: "warning",
        },
        success: schedule.enabled ? "پیام زمان‌بندی شد." : "پیام در صف ارسال قرار گرفت.",
        refresh: reload,
      });
      if (result?.ok) {
        setText("");
        setMedia(null);
        setShare(false);
        setSchedule(initialSchedule(data.send_days));
        onRowsChange([]);
        setToken(newRequestKey());
      }
    } finally {
      setPending(false);
    }
  };

  return (
    <div className={PREVIEW_LAYOUT}>
      <form className="flex min-w-0 flex-col gap-6" onSubmit={(event) => void send(event)} aria-label="ارسال پیام گروهی">
        <GlassSection title="مخاطبان" description="گروه دریافت‌کننده و فیلترهای آن را انتخاب کنید؛ شمار مخاطبان زنده به‌روز می‌شود.">
          <AudiencePicker data={data} draft={audience} onChange={setAudience} count={count} onRetry={retry} />
        </GlassSection>
        <GlassSection title="متن پیام">
          <TextAreaInput
            label={data.is_platform ? "متن پیام (HTML ساده تلگرام مجاز است)" : "متن پیام"}
            value={text}
            onChange={setText}
            rows={8}
            maxLength={limit}
            required
            placeholder="متن پیام…"
            help={
              <>
                <bdi className="num">{fa(text.length)}</bdi> از <bdi className="num">{fa(limit)}</bdi> نویسه · ارسال از صف انجام می‌شود؛ از اسپم خودداری کنید.
              </>
            }
          />
        </GlassSection>
        <MediaSection file={media} onChange={setMedia} />
        <GlassSection title="دکمه‌ها (اختیاری)" description={`تا ${fa(data.button_max)} دکمه زیر پیام؛ مشتری با یک لمس به همان بخش ربات می‌رود.`}>
          <ButtonEditor data={data} rows={rows} onChange={onRowsChange} />
          <SwitchInput
            label="قابل فوروارد"
            help="دکمه‌ها لینک ربات می‌شوند و با فوروارد پیام هم می‌مانند؛ فقط کسانی شمرده می‌شوند که وارد ربات شوند. بدون دکمه اثری ندارد."
            checked={share}
            onChange={setShare}
            disabled={rows.length === 0}
          />
        </GlassSection>
        <ScheduleSection draft={schedule} days={data.send_days} onChange={setSchedule} />
        <div className="flex flex-wrap items-center gap-3">
          <SubmitButton pending={pending} isDisabled={!canSend}>
            <Icon name="solar:plain-bold" size={20} />
            {reach !== null && reach > 0 ? `ارسال پیام به ${fa(reach)} نفر` : "ارسال پیام"}
          </SubmitButton>
          <Button variant="outline" className="!h-12 !rounded-lg" isPending={testing} isDisabled={!hasMessage || pending} onPress={() => void sendTest()}>
            <Icon name="solar:test-tube-linear" size={20} />
            ارسال آزمایشی
          </Button>
        </div>
      </form>
      <MessagePreview text={text} rows={rows} data={data} />
    </div>
  );
}
