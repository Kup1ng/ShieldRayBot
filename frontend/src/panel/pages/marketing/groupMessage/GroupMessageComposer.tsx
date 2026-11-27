"use client";

/** The group-message form: audience, text, buttons and the send, with the Telegram preview beside it. */

import { useState, type FormEvent } from "react";

import { Icon } from "@/icons/Icon";

import { run } from "../../../core/actions";
import { fa } from "../../../core/format";
import { SubmitButton, TextAreaInput } from "../../../ui/Fields";
import { GlassSection } from "../../../ui/Page";
import { PREVIEW_LAYOUT } from "../../../settings-ui/TelegramPreview";
import { ButtonEditor } from "../../messageButtons/ButtonEditor";
import { MessagePreview } from "../../messageButtons/MessagePreview";
import type { ButtonRow } from "../../messageButtons/types";
import { AudiencePicker } from "./AudiencePicker";
import { audienceParams, initialAudience, reachCount } from "./audience";
import { buildSendForm, newRequestKey } from "./compose";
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
  const [pending, setPending] = useState(false);
  // The key stays the same after a refused or lost send, so sending again can never queue the message twice;
  // an accepted send takes a new one.
  const [token, setToken] = useState(data.request_token);
  const { state: count, retry } = useAudienceCount(data.page_path, audienceParams(audience, data).toString());

  const reach = count.status === "ready" ? reachCount(count.count, data.recipient_limit) : null;
  const canSend = !pending && text.trim().length > 0 && reach !== null && reach > 0;

  const send = async (event: FormEvent) => {
    event.preventDefault();
    if (!canSend || count.status !== "ready" || reach === null) return;
    setPending(true);
    try {
      const result = await run(data.page_path, buildSendForm({ text, token, audience, rows }, data), {
        ask: {
          title: "ارسال پیام گروهی",
          text: `پیام برای ${fa(reach)} نفر در صف ارسال قرار می‌گیرد${count.label ? ` (${count.label})` : ""}. پیام‌های فرستاده‌شده برنمی‌گردند.`,
          confirmLabel: "ارسال",
          tone: "warning",
        },
        success: "پیام در صف ارسال قرار گرفت.",
        refresh: reload,
      });
      if (result?.ok) {
        setText("");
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
            maxLength={data.max_text}
            required
            placeholder="متن پیام…"
            help={
              <>
                <bdi className="num">{fa(text.length)}</bdi> از <bdi className="num">{fa(data.max_text)}</bdi> نویسه · ارسال از صف انجام می‌شود؛ از اسپم خودداری کنید.
              </>
            }
          />
        </GlassSection>
        <GlassSection title="دکمه‌ها (اختیاری)" description={`تا ${fa(data.button_max)} دکمه زیر پیام؛ مشتری با یک لمس به همان بخش ربات می‌رود.`}>
          <ButtonEditor data={data} rows={rows} onChange={onRowsChange} />
        </GlassSection>
        <div>
          <SubmitButton pending={pending} isDisabled={!canSend}>
            <Icon name="solar:plain-bold" size={20} />
            {reach !== null && reach > 0 ? `ارسال پیام به ${fa(reach)} نفر` : "ارسال پیام"}
          </SubmitButton>
        </div>
      </form>
      <MessagePreview text={text} rows={rows} data={data} />
    </div>
  );
}
