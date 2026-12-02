"use client";

/** The message as Telegram shows it: the text as plain text with its line breaks, the buttons two to a row. */

import { GlassSection } from "../../ui/Page";
import { previewRows } from "./buttonRows";
import type { ButtonEditorData, ButtonRow, ButtonTone } from "./types";

const TONE_CLASS: Record<ButtonTone, string> = {
  default: "bg-surface-secondary text-foreground",
  primary: "bg-accent/20 text-foreground",
  success: "bg-success/20 text-foreground",
  danger: "bg-danger/20 text-foreground",
};

type PreviewProps = {
  text: string;
  rows: ButtonRow[];
  data: Pick<ButtonEditorData, "button_target_groups" | "button_styles">;
};

export function MessagePreview({ text, rows, data }: PreviewProps) {
  const lines = previewRows(rows, data);
  return (
    <GlassSection title="پیش‌نمایش تلگرام" description="متن به‌صورت ساده نمایش داده می‌شود." className="xl:sticky xl:top-4">
      <div role="group" aria-label="پیش‌نمایش پیام در تلگرام" className="mx-auto flex w-full max-w-[340px] flex-col gap-1">
        <div className="min-h-16 rounded-xl rounded-ss-sm bg-surface-secondary p-3 text-sm leading-6 break-words whitespace-pre-wrap text-foreground" dir="auto">
          {text.trim() ? text : <span className="text-muted">متن پیام اینجا نمایش داده می‌شود</span>}
        </div>
        {lines.map((line, index) => (
          <div key={index} className="flex gap-1">
            {line.map((button) => (
              <span key={button.key} className={`min-w-0 flex-1 truncate rounded-md px-2 py-1.5 text-center text-xs ${TONE_CLASS[button.tone]}`} dir="auto">
                {button.label}
              </span>
            ))}
          </div>
        ))}
      </div>
    </GlassSection>
  );
}
