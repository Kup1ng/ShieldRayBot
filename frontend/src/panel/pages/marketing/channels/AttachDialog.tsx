"use client";

/** «دکمه برای پست موجود»: puts the bot's buttons under a post already in a channel, found by its t.me link. */

import { useState, type FormEvent } from "react";

import { run } from "../../../core/actions";
import { FormModal, SubmitButton, TextInput } from "../../../ui/Fields";
import { ButtonEditor } from "../../messageButtons/ButtonEditor";
import type { ButtonRow } from "../../messageButtons/types";
import { buildAttachForm, leaveWith } from "./channels";
import type { ChannelsData } from "./types";

const LINK_MAX = 256;

type Props = { open: boolean; onClose: () => void; data: ChannelsData };

function AttachForm({ data, onClose }: { data: ChannelsData; onClose: () => void }) {
  const [link, setLink] = useState("");
  const [rows, setRows] = useState<ButtonRow[]>([]);
  const [pending, setPending] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (pending || !link.trim() || rows.length === 0) return;
    setPending(true);
    try {
      const result = await run(`${data.page_path}/attach`, buildAttachForm(link, rows), {
        ask: { title: "قرار دادن دکمه‌ها", text: "دکمه‌ها زیر همین پست در کانال قرار می‌گیرند و دکمه‌های فعلی آن عوض می‌شوند.", confirmLabel: "قرار بده", tone: "warning" },
      });
      if (result?.ok) {
        onClose();
        leaveWith(result);
      }
    } finally {
      setPending(false);
    }
  };

  return (
    <form className="flex flex-col gap-4" onSubmit={(event) => void submit(event)} aria-label="دکمه برای پست موجود">
      <TextInput
        label="لینک پست در کانال"
        value={link}
        onChange={setLink}
        ltr
        required
        maxLength={LINK_MAX}
        placeholder="https://t.me/channel/123"
        help="پست باید در یکی از کانال‌های متصل باشد؛ لینکش را از «Copy Link» تلگرام بردارید."
      />
      <ButtonEditor data={data} rows={rows} onChange={setRows} />
      <div>
        <SubmitButton pending={pending} isDisabled={!link.trim() || rows.length === 0}>
          قرار دادن دکمه‌ها
        </SubmitButton>
      </div>
    </form>
  );
}

export function AttachDialog({ open, onClose, data }: Props) {
  return (
    <FormModal isOpen={open} onOpenChange={(next) => !next && onClose()} title="دکمه برای پست موجود" description="بدون ارسال پست تازه، دکمه‌های ربات را زیر پستی که از قبل در کانال هست می‌گذارد." size="lg">
      {open ? <AttachForm data={data} onClose={onClose} /> : null}
    </FormModal>
  );
}
