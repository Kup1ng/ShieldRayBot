"use client";

import { Button, Tooltip } from "@heroui/react";
import { useId, useState, type DragEvent } from "react";

import { Icon } from "@/icons/Icon";
import { useFilePreview } from "@/lib/useFilePreview";

import { useMini } from "../../state/store";
import { assertReadable, receiptKind, RECEIPT_ACCEPT, RECEIPT_FORMATS } from "./receiptFile";

type ReceiptDropProps = {
  file: File | null;
  onFile: (file: File | null) => void;
  title?: string;
  hint?: string;
};

const SIZE_FORMAT = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 1 });
const MB = 1024 * 1024;
const NOT_ALLOWED = `فقط عکس ${RECEIPT_FORMATS.join("، ")} پذیرفته می‌شود.`;
const ONE_ONLY = "فقط یک رسید را بارگذاری کنید.";
const CANNOT_OPEN = "این عکس در این دستگاه باز نشد؛ آن را با قالب JPG یا PNG بفرستید.";
// The row slides in; only transform and opacity animate.
const ENTER = "transition-[opacity,transform] duration-300 ease-out starting:translate-y-1 starting:opacity-0";

function sizeText(bytes: number): string {
  return bytes >= MB ? `${SIZE_FORMAT.format(bytes / MB)} مگابایت` : `${SIZE_FORMAT.format(Math.max(1, Math.round(bytes / 1024)))} کیلوبایت`;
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

/** The receipt in the bottom sheet, like the subscription QR. */
function ReceiptPreview({ file }: { file: File }) {
  const preview = useFilePreview(file);
  if (!preview) return <p className="py-10 text-center text-sm text-muted">در حال آماده‌سازی…</p>;
  return <img src={preview} alt="پیش‌نمایش رسید" className="max-h-[70vh] w-full rounded-lg bg-foreground/5 object-contain" />;
}

/** The chosen receipt: thumbnail, name, size and «بارگذاری شد», with view (a bottom sheet) and cancel. */
function AttachedReceipt({ file, onRemove }: { file: File; onRemove: () => void }) {
  const preview = useFilePreview(file);
  const { openSheet } = useMini();
  return (
    <div className={`flex items-center gap-3 rounded-lg border border-success/40 bg-success/8 p-2.5 ${ENTER}`}>
      <span className="size-12 shrink-0 overflow-hidden rounded-md bg-foreground/8">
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
      <RowAction label="مشاهدهٔ رسید" icon="solar:eye-linear" onPress={() => openSheet({ title: "رسید پرداخت", render: () => <ReceiptPreview file={file} /> })} />
      <RowAction label="لغو رسید" icon="solar:close-circle-linear" onPress={onRemove} tone="text-danger" />
    </div>
  );
}

/** A receipt the customer took back: it stays listed as cancelled until they restore it or pick another. */
function CancelledReceipt({ file, onRestore }: { file: File; onRestore: () => void }) {
  return (
    <div role="status" className={`flex items-center gap-3 rounded-lg border border-dashed border-border p-2.5 ${ENTER}`}>
      <span className="inline-flex size-12 shrink-0 items-center justify-center rounded-md bg-foreground/8 text-muted">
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
 * Figma «بارگذاری رسید کارت به کارت»: a dashed drop zone that also opens the file picker. One photo
 * only, as PNG, WEBP, JPG/JPEG or HEIC (one this device can open). A chosen receipt shows as uploaded
 * (view it in a bottom sheet, or cancel it); a cancelled one stays listed until it is restored.
 */
export function ReceiptDrop({ file, onFile, title = "بارگذاری رسید کارت به کارت", hint = "عکس نباید بیشتر از ۸ مگابایت باشد" }: ReceiptDropProps) {
  const inputId = useId();
  const [dragging, setDragging] = useState(false);
  const [preparing, setPreparing] = useState(false);
  const [cancelled, setCancelled] = useState<File | null>(null);
  const [rejected, setRejected] = useState("");

  const choose = async (picked: File[]) => {
    if (!picked.length) return;
    if (picked.length > 1) return setRejected(ONE_ONLY);
    const kind = receiptKind(picked[0]);
    if (!kind) return setRejected(NOT_ALLOWED);
    setRejected("");
    setPreparing(true);
    try {
      await assertReadable(picked[0], kind);
      setCancelled(null);
      onFile(picked[0]);
    } catch {
      setRejected(CANNOT_OPEN);
    } finally {
      setPreparing(false);
    }
  };

  const onDrop = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault();
    setDragging(false);
    void choose(Array.from(event.dataTransfer.files ?? []));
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
            aria-busy={preparing}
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
            <span aria-hidden className="inline-flex size-10 items-center justify-center rounded-md bg-[var(--eclipse)] text-white dark:bg-white dark:text-[var(--eclipse)]">
              <Icon name="solar:gallery-bold" size={24} />
            </span>
            <span className="text-sm text-foreground">
              {preparing ? "در حال بررسی عکس…" : (
                <>
                  عکس را اینجا رها کنید یا <span className="font-semibold text-accent">انتخاب کنید</span>
                </>
              )}
            </span>
            <span className="ltr text-xs text-muted">{RECEIPT_FORMATS.join(", ")}</span>
            <input
              id={inputId}
              type="file"
              name="receipt"
              accept={RECEIPT_ACCEPT}
              disabled={preparing}
              className="sr-only"
              onChange={(event) => {
                void choose(Array.from(event.target.files ?? []));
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
