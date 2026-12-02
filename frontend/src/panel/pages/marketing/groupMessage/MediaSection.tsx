"use client";

/** The optional photo or video of a group message: a picker, the chosen file's name and a way to remove it. */

import { Button } from "@heroui/react";
import { useRef } from "react";

import { Icon } from "@/icons/Icon";

import { GlassSection } from "../../../ui/Page";

type Props = { file: File | null; onChange: (file: File | null) => void };

export function MediaSection({ file, onChange }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const choose = (picked: File | null) => {
    onChange(picked);
    // The same file can be picked again after removing it.
    if (input.current) input.current.value = "";
  };
  return (
    <GlassSection title="تصویر یا ویدیو (اختیاری)" description="با فایل، متن به توضیح زیر آن تبدیل می‌شود و سقف نویسه کمتر است.">
      <input
        ref={input}
        type="file"
        name="media"
        accept="image/*,video/*"
        className="sr-only"
        tabIndex={-1}
        aria-label="فایل تصویر یا ویدیو"
        onChange={(event) => onChange(event.target.files?.[0] ?? null)}
      />
      {file ? (
        <div className="inset-tile flex items-center justify-between gap-3 rounded-lg p-3">
          <span className="min-w-0 truncate text-sm" dir="ltr" title={file.name}>
            {file.name}
          </span>
          <Button size="sm" variant="ghost" onPress={() => choose(null)}>
            <Icon name="solar:trash-bin-trash-linear" size={18} />
            حذف فایل
          </Button>
        </div>
      ) : (
        <div>
          <Button variant="outline" onPress={() => input.current?.click()}>
            <Icon name="solar:gallery-bold" size={20} />
            انتخاب فایل
          </Button>
        </div>
      )}
    </GlassSection>
  );
}
