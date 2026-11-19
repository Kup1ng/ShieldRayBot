"use client";

import { Button, Tooltip } from "@heroui/react";

import { CopyGlyph, useCopyFeedback } from "@/components/ui/CopyFeedback";

import { useMini } from "../../state/store";

/** A labelled value (link, code) with a copy button; the value stays left-to-right. */
export function CopyRow({ label, value }: { label: string; value: string }) {
  const { notify } = useMini();
  const { copied, copy } = useCopyFeedback();
  const onCopy = async () => {
    if (!(await copy(value))) notify("کپی انجام نشد", "err");
  };
  return (
    <div className="flex items-center gap-2 rounded-lg bg-surface/70 p-2 ps-3">
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="text-xs text-muted">{label}</span>
        <bdi className="ltr truncate text-sm font-semibold text-foreground">{value}</bdi>
      </div>
      <Tooltip delay={600}>
        <Button isIconOnly size="sm" variant="ghost" aria-label={`کپی ${label}`} onPress={() => void onCopy()}>
          <CopyGlyph copied={copied} size={22} />
        </Button>
        <Tooltip.Content>
          <p>{copied ? "کپی شد" : "کپی"}</p>
        </Tooltip.Content>
      </Tooltip>
    </div>
  );
}
