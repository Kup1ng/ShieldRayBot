"use client";

import { Button, Tooltip } from "@heroui/react";
import { useId, useState, type DragEvent } from "react";

import { Icon } from "@/icons/Icon";
import { useFilePreview } from "@/lib/useFilePreview";

type ReceiptDropProps = {
  file: File | null;
  onFile: (file: File | null) => void;
  title?: string;
  hint?: string;
};

const SIZE_FORMAT = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 1 });
const MB = 1024 * 1024;
const NOT_AN_IMAGE = "این فایل عکس نیست؛ عکس JPG یا PNG رسید را انتخاب کنید.";
// The row and the preview slide in; only transform and opacity animate.
const ENTER = "transition-[opacity,transform] duration-300 ease-out starting:translate-y-1 starting:opacity-0";

function sizeText(bytes: number): string {
  return bytes >= MB ? `${SIZE_FORMAT.format(bytes / MB)} مگابایت` : `${SIZE_FORMAT.format(Math.max(1, Math.round(bytes / 1024)))} کیلوبایت`;
}

function isImage(file: File): boolean {
  return /^image\//.test(String(file.type || ""));
}

function RowAction({ label, icon, onPress, tone = "" }: { label: string; icon: string; onPress: () => void; tone?: string }) {
  return (
    <Tooltip delay={600}>
      <Button isIconOnly size="sm" variant="ghost" aria-label={label} onPress={onPress} className={tone}>
        <Icon name={icon} size={20} />
      </Button>
      <Tooltip.Content>
        <p>{label}</p>
      </Tooltip.Content>
    </Tooltip>
  );
}

/** The chosen receipt: thumbnail, name, size and «بارگذاری شد», with view and cancel. */
function AttachedReceipt({ file, onRemove }: { file: File; onRemove: () => void }) {
  const preview = useFilePreview(file);
  const [open, setOpen] = useState(false);
  return (
    <div className={`flex flex-col gap-3 ${ENTER}`}>
      <div className="flex items-center gap-3 rounded-lg border border-success/40 bg-success/8 p-2.5">
        <span className="size-12 shrink-0 overflow-hidden rounded-[10px] bg-foreground/8">
          {preview ? <img src={preview} alt="" className="size-full object-cover" /> : null}
        </span>
        <span className="flex min-w-0 flex-1 flex-col gap-0.5">
          <bdi className="ltr truncate text-start text-sm font-medium text-foreground">{file.name}</bdi>
          {/* Each part stays whole; on a narrow phone the size moves to its own line. */}
          <span className="flex flex-wrap items-center gap-x-1.5 text-xs">
            <span className="inline-flex items-center gap-1 whitespace-nowrap text-success">
              <Icon name="solar:check-circle-bold" size={14} />
              بارگذاری شد
            </span>
            <span className="whitespace-nowrap text-muted">{sizeText(file.size)}</span>
          </span>
        </span>
        <RowAction label={open ? "بستن رسید" : "مشاهدهٔ رسید"} icon={open ? "solar:eye-closed-linear" : "solar:eye-linear"} onPress={() => setOpen((v) => !v)} />
        <RowAction label="لغو رسید" icon="solar:close-circle-linear" onPress={onRemove} tone="text-danger" />
      </div>
      {open && preview ? (
        <img src={preview} alt="پیش‌نمایش رسید" className={`max-h-96 w-full rounded-lg bg-foreground/5 object-contain ${ENTER}`} />
      ) : null}
    </div>
  );
}

/** A receipt the customer took back: it stays listed as cancelled until they restore it or pick another. */
function CancelledReceipt({ file, onRestore }: { file: File; onRestore: () => void }) {
  return (
    <div role="status" className={`flex items-center gap-3 rounded-lg border border-dashed border-border p-2.5 ${ENTER}`}>
      <span className="inline-flex size-12 shrink-0 items-center justify-center rounded-[10px] bg-foreground/8 text-muted">
        <Icon name="solar:gallery-remove-linear" size={22} />
      </span>
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <bdi className="ltr truncate text-start text-sm text-muted line-through">{file.name}</bdi>
        <span className="text-xs text-danger">لغو شد</span>
      </span>
      <Button size="sm" variant="ghost" onPress={onRestore} className="shrink-0">
        بازگرداندن
      </Button>
    </div>
  );
}

/**
 * Figma «بارگذاری رسید کارت به کارت»: a dashed drop zone that also opens the file picker. A chosen
 * receipt shows as uploaded (view or cancel it); a cancelled one stays listed until it is restored.
 */
export function ReceiptDrop({ file, onFile, title = "بارگذاری رسید کارت به کارت", hint = "عکس نباید بیشتر از ۸ مگابایت باشد" }: ReceiptDropProps) {
  const inputId = useId();
  const [dragging, setDragging] = useState(false);
  const [cancelled, setCancelled] = useState<File | null>(null);
  const [rejected, setRejected] = useState("");

  const choose = (picked: File | null | undefined) => {
    if (!picked) return;
    if (!isImage(picked)) {
      setRejected(NOT_AN_IMAGE);
      return;
    }
    setRejected("");
    setCancelled(null);
    onFile(picked);
  };

  const onDrop = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault();
    setDragging(false);
    choose(event.dataTransfer.files?.[0]);
  };

  return (
    <section className="inset-tile flex flex-col gap-4 rounded-lg p-4" aria-label={title}>
      <div className="flex flex-col gap-1">
        <h2 className="text-base font-medium text-foreground">{title}</h2>
        <p className="text-xs text-muted">{hint}</p>
      </div>
      {file ? (
        <AttachedReceipt
          file={file}
          onRemove={() => {
            setCancelled(file);
            onFile(null);
          }}
        />
      ) : (
        <>
          <label
            htmlFor={inputId}
            onDragOver={(event) => {
              event.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            className={`flex cursor-pointer flex-col items-center gap-3 rounded-lg border-2 border-dashed px-4 py-7 text-center transition-colors focus-within:ring-2 focus-within:ring-focus ${
              dragging ? "border-accent bg-accent-soft" : "border-border-secondary"
            }`}
          >
            <span aria-hidden className="inline-flex size-10 items-center justify-center rounded-[10px] bg-[var(--eclipse)] text-white dark:bg-white dark:text-[var(--eclipse)]">
              <Icon name="solar:gallery-bold" size={24} />
            </span>
            <span className="text-sm text-foreground">
              عکس را اینجا رها کنید یا <span className="font-semibold text-accent">انتخاب کنید</span>
            </span>
            <span className="ltr text-xs text-muted">PNG, JPEG, JPG</span>
            <input
              id={inputId}
              type="file"
              name="receipt"
              accept="image/jpeg,image/png,image/*"
              className="sr-only"
              onChange={(event) => {
                choose(event.target.files?.[0]);
                // Picking the same photo again after a cancel must still fire a change.
                event.target.value = "";
              }}
            />
          </label>
          {cancelled ? (
            <CancelledReceipt
              file={cancelled}
              onRestore={() => {
                setCancelled(null);
                onFile(cancelled);
              }}
            />
          ) : null}
        </>
      )}
      {rejected ? (
        <p role="alert" className="flex items-center gap-1.5 text-xs text-danger">
          <Icon name="solar:danger-circle-linear" size={16} className="shrink-0" />
          {rejected}
        </p>
      ) : null}
    </section>
  );
}
