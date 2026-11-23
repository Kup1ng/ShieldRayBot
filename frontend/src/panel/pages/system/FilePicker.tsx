"use client";

import { Button, Tooltip } from "@heroui/react";
import { useId, useRef, type ReactNode } from "react";

import { Icon } from "@/icons/Icon";

import { fa } from "../../core/format";

/**
 * A file chooser in the panel's own words: the browser's control stays in the page for forms and
 * screen readers but is hidden, because it prints «Choose File / No file chosen» in the browser's
 * language. The visible row shows the picked name and size, «انتخاب فایل» (or «تغییر فایل»), and a
 * way to take the file back; the label and help are tied to the input.
 */
export function FilePicker({
  label,
  accept,
  file,
  onFile,
  help,
  required,
  disabled,
}: {
  label: ReactNode;
  accept: string;
  file: File | null;
  onFile: (file: File | null) => void;
  help?: ReactNode;
  required?: boolean;
  disabled?: boolean;
}) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const clear = () => {
    onFile(null);
    if (input.current) input.current.value = "";
  };
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium text-foreground">
        {label}
      </label>
      <input
        ref={input}
        id={id}
        type="file"
        accept={accept}
        required={required}
        disabled={disabled}
        tabIndex={-1}
        aria-describedby={help ? `${id}-help` : undefined}
        onChange={(event) => onFile(event.currentTarget.files?.[0] ?? null)}
        className="sr-only"
      />
      <div className="flex min-w-0 items-center gap-3 rounded-lg border border-dashed border-border bg-surface p-2 ps-3">
        <Icon
          name={file ? "solar:check-circle-bold" : "solar:upload-linear"}
          size={20}
          className={`shrink-0 ${file ? "text-success" : "text-muted"}`}
        />
        <span className="flex min-w-0 flex-1 items-center gap-2 text-sm">
          {file ? (
            <>
              <bdi dir="ltr" title={file.name} className="min-w-0 truncate text-foreground">
                {file.name}
              </bdi>
              <span className="shrink-0 whitespace-nowrap text-xs text-muted">
                <span className="num">{fa(Math.max(1, Math.round(file.size / 1024)))}</span> کیلوبایت
              </span>
            </>
          ) : (
            <span className="truncate text-muted">فایلی انتخاب نشده</span>
          )}
        </span>
        {file ? (
          <Tooltip delay={600}>
            <Button isIconOnly size="sm" variant="ghost" aria-label="برداشتن فایل" onPress={clear} isDisabled={disabled}>
              <Icon name="solar:close-circle-linear" size={20} />
            </Button>
            <Tooltip.Content>
              <p>برداشتن فایل</p>
            </Tooltip.Content>
          </Tooltip>
        ) : null}
        <Button size="sm" variant="secondary" className="shrink-0" onPress={() => input.current?.click()} isDisabled={disabled}>
          {file ? "تغییر فایل" : "انتخاب فایل"}
        </Button>
      </div>
      {help ? (
        <p id={`${id}-help`} className="text-xs text-muted">
          {help}
        </p>
      ) : null}
    </div>
  );
}
