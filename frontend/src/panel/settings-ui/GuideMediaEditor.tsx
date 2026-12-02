"use client";

/**
 * The image tutorial (photo steps, each with its text) and the video tutorials (each with a title)
 * of one saved guide. Every change goes to its own endpoint at once and the server answers with
 * the guide's media; the settings form never carries file names, file ids or captions.
 */

import { useRef, useState, type FormEvent } from "react";

import { Icon } from "@/icons/Icon";

import { confirm } from "../core/confirm";
import { fa } from "../core/format";
import { usePanelSession } from "../core/session";
import { FormModal as ShortFormModal } from "../pages/users/FormModal";
import { RowMenu, type MenuAction } from "../ui/Data";
import { FormModal, TextInput } from "../ui/Fields";
import {
  CAPTION_MAX,
  MAX_MEDIA,
  PHOTO_TYPES,
  VIDEO_TYPES,
  mediaLabel,
  safePreview,
  splitMedia,
  tidyCaption,
  uploadProblem,
  usageText,
  type MediaKind,
} from "./guideMedia";
import { answerError, postForm } from "./rawPost";
import type { GuideMediaItem } from "./types";

type MediaAnswer = { ok?: boolean; media?: GuideMediaItem[]; error?: string };
type Action = "upload" | "delete" | "move" | "caption";
type Status = { text: string; error: boolean } | null;

const SECTIONS: Record<MediaKind, { title: string; description: string; add: string; accept: string; limits: string; empty: string; captionLabel: string; noCaption: string; icon: string }> = {
  photo: {
    title: "آموزش تصویری (مرحله‌ای)",
    description: "هر عکس یک مرحله است؛ مشتری در مینی‌اپ مراحل را یکی‌یکی و به همین ترتیب می‌بیند و در ربات همه با هم فرستاده می‌شوند.",
    add: "افزودن عکس مرحله",
    accept: PHOTO_TYPES.join(","),
    limits: "عکس JPG، PNG یا WebP تا ۱۰ مگابایت.",
    empty: "هنوز مرحله‌ای اضافه نشده است.",
    captionLabel: "توضیح مرحله",
    noCaption: "بدون توضیح",
    icon: "solar:gallery-linear",
  },
  video: {
    title: "آموزش ویدیویی",
    description: "ویدیوها در مینی‌اپ همان‌جا پخش می‌شوند و در ربات بعد از مراحل می‌آیند.",
    add: "افزودن ویدیو",
    accept: VIDEO_TYPES.join(","),
    limits: "ویدیوی MP4 تا ۵۰ مگابایت.",
    empty: "هنوز ویدیویی اضافه نشده است.",
    captionLabel: "عنوان ویدیو",
    noCaption: "بدون عنوان",
    icon: "solar:videocamera-record-linear",
  },
};

/** A small picture of the item; a video shows its first frame. Display only: the row's menu holds the actions. */
function Thumb({ item, kind }: { item: GuideMediaItem; kind: MediaKind }) {
  const src = safePreview(item.preview);
  return (
    <span className="flex size-14 shrink-0 items-center justify-center overflow-hidden rounded-sm bg-surface-secondary text-muted">
      {src && kind === "photo" ? <img src={src} alt="" className="size-full object-cover" /> : null}
      {src && kind === "video" ? <video src={src} preload="metadata" muted playsInline aria-hidden className="size-full object-cover" /> : null}
      {!src ? <Icon name={SECTIONS[kind].icon} size={20} /> : null}
    </span>
  );
}

function MediaRow({ item, kind, index, count, onAction }: { item: GuideMediaItem; kind: MediaKind; index: number; count: number; onAction: (id: string, item: GuideMediaItem, label: string) => void }) {
  const label = mediaLabel(kind, index);
  const caption = item.caption ?? "";
  const actions: MenuAction[] = [
    { id: "caption", label: kind === "video" ? "ویرایش عنوان" : "ویرایش توضیح", icon: "solar:pen-linear", onAction: () => onAction("caption", item, label) },
    ...(safePreview(item.preview) ? [{ id: "preview", label: "پیش‌نمایش", icon: "solar:eye-linear", onAction: () => onAction("preview", item, label) }] : []),
    ...(index > 0 ? [{ id: "up", label: "انتقال به قبل", icon: "solar:alt-arrow-up-linear", onAction: () => onAction("up", item, label) }] : []),
    ...(index < count - 1 ? [{ id: "down", label: "انتقال به بعد", icon: "solar:alt-arrow-down-linear", onAction: () => onAction("down", item, label) }] : []),
    { id: "remove", label: "حذف", icon: "solar:trash-bin-minimalistic-linear", danger: true, onAction: () => onAction("remove", item, label) },
  ];
  return (
    <li className="inset-tile flex items-center gap-3 rounded-lg p-2">
      <Thumb item={item} kind={kind} />
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="text-sm font-medium text-foreground">{label}</span>
        <span className={`truncate text-xs ${caption ? "text-foreground/80" : "text-muted"}`} title={caption || undefined}>
          {caption || SECTIONS[kind].noCaption}
        </span>
        {item.missing ? <span className="text-xs text-danger">فایل روی سرور نیست؛ دوباره آپلود کنید.</span> : null}
        {item.from_bot ? <span className="text-xs text-muted">فرستاده‌شده در ربات؛ مشتری آن را در چت ربات می‌بیند.</span> : null}
      </span>
      <RowMenu label={`کارهای ${label}`} actions={actions} />
    </li>
  );
}

function UploadButton({ kind, disabled, onFile }: { kind: MediaKind; disabled: boolean; onFile: (file: File) => void }) {
  return (
    <label className={`inset-tile flex w-fit items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium focus-within:ring-2 focus-within:ring-focus ${disabled ? "cursor-not-allowed opacity-60" : "cursor-pointer"}`}>
      <Icon name="solar:upload-linear" size={20} />
      {SECTIONS[kind].add}
      <input
        type="file"
        className="sr-only"
        accept={SECTIONS[kind].accept}
        disabled={disabled}
        onChange={(event) => {
          const file = event.currentTarget.files?.[0];
          event.currentTarget.value = "";
          if (file) onFile(file);
        }}
      />
    </label>
  );
}

function MediaSection({ kind, items, canUpload, onFile, onAction }: { kind: MediaKind; items: GuideMediaItem[]; canUpload: boolean; onFile: (file: File) => void; onAction: (id: string, item: GuideMediaItem, label: string) => void }) {
  const section = SECTIONS[kind];
  return (
    <fieldset className="flex min-w-0 flex-col gap-3 rounded-lg border border-border p-3">
      <legend className="px-1 text-sm font-medium text-foreground">{section.title}</legend>
      <p className="text-xs text-muted">{section.description}</p>
      {items.length ? (
        <ul className="flex flex-col gap-2" aria-label={section.title}>
          {items.map((item, index) => (
            <MediaRow key={item.id} item={item} kind={kind} index={index} count={items.length} onAction={onAction} />
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted">{section.empty}</p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <UploadButton kind={kind} disabled={!canUpload} onFile={onFile} />
        <span className="text-xs text-muted">{section.limits}</span>
      </div>
    </fieldset>
  );
}

function CaptionDialog({ target, pending, onClose, onSave }: { target: { item: GuideMediaItem; kind: MediaKind; label: string } | null; pending: boolean; onClose: () => void; onSave: (caption: string) => void }) {
  const [text, setText] = useState(target?.item.caption ?? "");
  const { value, length, tooLong } = tidyCaption(text);
  const kind = target?.kind ?? "photo";
  // The dialog's own form sits in a portal inside the settings form's React tree: its submit must not save the page.
  const stop = (event: FormEvent) => event.stopPropagation();
  return (
    <div onSubmit={stop}>
      <ShortFormModal
        open={target !== null}
        onClose={onClose}
        title={`${SECTIONS[kind].captionLabel} — ${target?.label ?? ""}`}
        description={kind === "video" ? "بالای ویدیو در مینی‌اپ و زیر آن در ربات دیده می‌شود." : "زیر عکس این مرحله در مینی‌اپ و ربات دیده می‌شود."}
        icon={SECTIONS[kind].icon}
        tone="blue"
        submitLabel="ذخیره"
        pending={pending}
        canSubmit={!tooLong}
        onSubmit={() => onSave(value)}
        size="sm"
      >
        <TextInput
          label={SECTIONS[kind].captionLabel}
          value={text}
          onChange={setText}
          placeholder={kind === "video" ? "مثلاً اتصال در آیفون" : "مثلاً دکمهٔ + را بزنید"}
          help={tooLong ? `حداکثر ${fa(CAPTION_MAX)} نویسه؛ ${fa(length - CAPTION_MAX)} نویسه کم کنید.` : `${fa(length)} از ${fa(CAPTION_MAX)} نویسه؛ خالی بگذارید تا حذف شود.`}
        />
        {tooLong ? (
          <p role="alert" className="text-xs text-danger">
            متن بلندتر از حد مجاز است.
          </p>
        ) : null}
      </ShortFormModal>
    </div>
  );
}

function PreviewDialog({ target, onClose }: { target: { item: GuideMediaItem; kind: MediaKind; label: string } | null; onClose: () => void }) {
  const src = safePreview(target?.item.preview);
  return (
    <FormModal isOpen={target !== null && Boolean(src)} onOpenChange={(open) => !open && onClose()} title={target?.label ?? ""} description={target?.item.caption || undefined} size="md">
      {src && target?.kind === "video" ? <video src={src} controls playsInline preload="metadata" className="aspect-video w-full rounded-lg" /> : null}
      {src && target?.kind === "photo" ? <img src={src} alt={target.item.caption || target.label} className="max-h-[70vh] w-full rounded-lg object-contain" /> : null}
    </FormModal>
  );
}

type Target = { item: GuideMediaItem; kind: MediaKind; label: string };

/** The guide's two media lists; `saved` is false for a guide the server does not hold yet. */
export function GuideMediaEditor({ guideId, base, items, saved, onItems }: { guideId: string; base: string; items: GuideMediaItem[]; saved: boolean; onItems: (items: GuideMediaItem[]) => void }) {
  const { session } = usePanelSession();
  const [busy, setBusy] = useState<Action | "">("");
  const running = useRef(false);
  const [status, setStatus] = useState<Status>(null);
  const [editing, setEditing] = useState<Target | null>(null);
  const [viewing, setViewing] = useState<Target | null>(null);
  const lists = splitMedia(items);
  const full = items.length >= MAX_MEDIA;

  const send = async (action: Action, fields: Record<string, string | Blob>, done: string): Promise<boolean> => {
    if (running.current) return false;
    running.current = true;
    setBusy(action);
    setStatus(action === "upload" ? { text: "در حال آپلود…", error: false } : null);
    const answer = await postForm<MediaAnswer>(`${base}/${action}`, { guide_id: guideId, ...fields }, session.csrf_token);
    running.current = false;
    setBusy("");
    if (answer.body?.ok && answer.body.media) {
      onItems(answer.body.media);
      setStatus({ text: done, error: false });
      return true;
    }
    setStatus({ text: answerError(answer), error: true });
    return false;
  };
  const upload = (file: File, kind: MediaKind) => {
    const problem = uploadProblem(file, kind);
    if (problem) setStatus({ text: problem, error: true });
    else void send("upload", { file }, kind === "video" ? "ویدیو اضافه شد." : "مرحله اضافه شد.");
  };
  const remove = async (target: Target) => {
    const sure = await confirm(`${target.label} حذف شود؟`, { description: "فایل از این آموزش و از سرور پاک می‌شود و برگشت ندارد.", confirmLabel: "حذف فایل", tone: "danger" });
    if (sure) await send("delete", { media_id: target.item.id }, `${target.label} حذف شد.`);
  };
  const act = (kind: MediaKind) => (id: string, item: GuideMediaItem, label: string) => {
    const target = { item, kind, label };
    if (id === "caption") setEditing(target);
    else if (id === "preview") setViewing(target);
    else if (id === "up" || id === "down") void send("move", { media_id: item.id, direction: id }, "ترتیب ذخیره شد.");
    else if (id === "remove") void remove(target);
  };
  const saveCaption = async (caption: string) => {
    if (!editing) return;
    if (await send("caption", { media_id: editing.item.id, caption }, caption ? "متن ذخیره شد." : "متن حذف شد.")) setEditing(null);
  };

  return (
    <div className="flex min-w-0 flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-medium text-foreground">آموزش تصویری و ویدیویی</span>
        <span className="num text-xs text-muted">{usageText(items.length)}</span>
      </div>
      {(["photo", "video"] as const).map((kind) => (
        <MediaSection key={kind} kind={kind} items={lists[kind]} canUpload={saved && !full && !busy} onFile={(file) => upload(file, kind)} onAction={act(kind)} />
      ))}
      {!saved ? <p className="text-xs text-muted">برای افزودن عکس و ویدیو به آموزش تازه، اول تنظیمات را ذخیره کنید.</p> : null}
      {saved && full ? <p className="text-xs text-muted">{`هر آموزش حداکثر ${fa(MAX_MEDIA)} فایل دارد (یک آلبوم تلگرام)؛ برای افزودن، یکی را حذف کنید.`}</p> : null}
      {status ? (
        <p role={status.error ? "alert" : "status"} className={`text-xs ${status.error ? "text-danger" : "text-muted"}`}>
          {status.text}
        </p>
      ) : null}
      <CaptionDialog key={editing?.item.id ?? "none"} target={editing} pending={busy === "caption"} onClose={() => setEditing(null)} onSave={(caption) => void saveCaption(caption)} />
      <PreviewDialog target={viewing} onClose={() => setViewing(null)} />
    </div>
  );
}
