"use client";

import { Button, Chip, Skeleton } from "@heroui/react";
import { useEffect, useSyncExternalStore } from "react";

import { BrandMark } from "@/components/shell/BrandMark";
import { CrystalBackdrop } from "@/components/shell/CrystalBackdrop";
import { ThemeToggle } from "@/components/shell/ThemeToggle";
import { CopyTextButton } from "@/components/ui/CopyFeedback";
import { IconTile } from "@/components/ui/IconTile";

import { codeSegments, kickerOf, openLink, readNotice, toneStyle, type Notice, type NoticeGuide } from "./notice";

const DEFAULT_BRAND = "ShieldRay";

/** Text with its backtick spans shown as inline code (left to right, whatever the language around it). */
function RichText({ value }: { value: string }) {
  return (
    <>
      {codeSegments(value).map((part, index) =>
        part.code ? (
          <code key={index} dir="ltr" className="rounded bg-surface-secondary px-1.5 py-0.5 font-mono text-xs text-foreground">
            {part.text}
          </code>
        ) : (
          <span key={index}>{part.text}</span>
        ),
      )}
    </>
  );
}

function Guide({ guide }: { guide: NoticeGuide }) {
  return (
    <section aria-label={guide.heading || "راهنما"} className="inset-tile flex flex-col gap-3 rounded-lg p-4 text-start">
      {guide.heading ? <h2 className="text-sm font-semibold text-foreground">{guide.heading}</h2> : null}
      {guide.steps.length ? (
        <ol className="flex flex-col gap-3">
          {guide.steps.map((step, index) => (
            <li key={index} className="flex flex-col gap-1.5">
              {step.title ? <strong className="text-sm text-foreground">{step.title}</strong> : null}
              {step.body ? (
                <p className="text-sm leading-7 text-muted">
                  <RichText value={step.body} />
                </p>
              ) : null}
              {step.code ? (
                <div className="flex flex-col gap-2">
                  <pre dir="ltr" className="overflow-x-auto rounded-lg bg-surface-secondary p-3 text-start font-mono text-xs leading-6 text-foreground">
                    <code>{step.code}</code>
                  </pre>
                  <div>
                    <CopyTextButton value={step.code} ariaLabel="کپی دستور">
                      کپی دستور
                    </CopyTextButton>
                  </div>
                </div>
              ) : null}
            </li>
          ))}
        </ol>
      ) : null}
      {guide.note ? (
        <p className="text-xs leading-6 text-muted">
          <RichText value={guide.note} />
        </p>
      ) : null}
    </section>
  );
}

function Actions({ notice }: { notice: Notice }) {
  const { primary, secondary, form } = notice;
  if (!primary && !secondary && !form) return null;
  return (
    <div className="flex flex-col gap-2">
      {form ? (
        <form method="post" action={form.action} className="flex flex-col">
          {form.fields.map((field) => (
            <input key={field.name} type="hidden" name={field.name} value={field.value} />
          ))}
          <Button type="submit" fullWidth className="button--ink !h-12 !rounded-lg text-sm">
            {form.submit_label || "ادامه"}
          </Button>
        </form>
      ) : null}
      {primary ? (
        <Button fullWidth className="button--ink !h-12 !rounded-lg text-sm" onPress={() => openLink(primary)}>
          {primary.label}
        </Button>
      ) : null}
      {secondary ? (
        <Button fullWidth variant="outline" className="!h-12 !rounded-lg text-sm" onPress={() => openLink(secondary)}>
          {secondary.label}
        </Button>
      ) : null}
    </div>
  );
}

/** The card: the tone's icon, the HTTP code, the title and message, then the guide and the buttons. */
export function NoticeCard({ notice }: { notice: Notice }) {
  const tone = toneStyle(notice.tone);
  const kicker = kickerOf(notice.tone);
  return (
    <main aria-labelledby="notice-title" className="glass flex flex-col gap-5 rounded-xl p-6">
      <div className="flex flex-col items-center gap-3 text-center">
        <IconTile icon={tone.icon} tone={tone.tile} size="lg" />
        {kicker ? (
          <Chip size="sm" variant="soft">
            <Chip.Label>
              <bdi dir="ltr">{kicker}</bdi>
            </Chip.Label>
          </Chip>
        ) : null}
        <h1 id="notice-title" className="text-2xl font-bold text-foreground">
          {notice.title}
        </h1>
        {notice.message ? <p className="text-sm leading-7 text-muted">{notice.message}</p> : null}
        {notice.details.map((line, index) => (
          <p key={index} className="text-sm text-foreground/80">
            {line}
          </p>
        ))}
        {notice.ref ? (
          <p dir="ltr" className="text-xs text-muted">
            ref {notice.ref}
          </p>
        ) : null}
      </div>
      {notice.guide ? <Guide guide={notice.guide} /> : null}
      <Actions notice={notice} />
    </main>
  );
}

function CardPlaceholder() {
  return (
    <div className="glass flex flex-col items-center gap-4 rounded-xl p-6" aria-busy="true" aria-label="در حال بارگذاری">
      <Skeleton className="size-10 rounded-[10px]" />
      <Skeleton className="h-7 w-2/3 rounded-lg" />
      <Skeleton className="h-4 w-full rounded-lg" />
    </div>
  );
}

function CardMissing() {
  return (
    <main className="glass flex flex-col items-center gap-3 rounded-xl p-6 text-center">
      <h1 className="text-2xl font-bold text-foreground">صفحه‌ای برای نمایش نیست</h1>
      <p className="text-sm text-muted">این آدرس را از مسیر خودش باز کنید.</p>
      <Button className="button--ink !h-12 !rounded-lg text-sm" onPress={() => window.location.assign("/")}>
        رفتن به صفحهٔ اصلی
      </Button>
    </main>
  );
}

const NO_SUBSCRIPTION = () => () => undefined;

// The notice is re-read only when the tag's text changes, so React sees a stable value.
let cached: { raw: string | null; notice: Notice | null } = { raw: null, notice: null };

function currentNotice(): Notice | null {
  const raw = document.querySelector('meta[name="pg-notice"]')?.getAttribute("content") ?? null;
  if (raw !== cached.raw) cached = { raw, notice: readNotice() };
  return cached.notice;
}

/** The server renders the page without its notice; the browser reads it from the tag in the head. */
function useNotice(): { notice: Notice | null; ready: boolean } {
  const ready = useSyncExternalStore(NO_SUBSCRIPTION, () => true, () => false);
  const notice = useSyncExternalStore(NO_SUBSCRIPTION, currentNotice, () => null);
  return { notice, ready };
}

/**
 * The public notice page: no panel chrome and no sign-in. Error pages, the setup gate and the
 * result a payer sees after the payment page all come here.
 */
export function StatusPage() {
  const { notice, ready } = useNotice();
  useEffect(() => {
    if (notice?.document_title) document.title = notice.document_title;
  }, [notice]);
  const brand = notice?.brand || DEFAULT_BRAND;
  return (
    <>
      <CrystalBackdrop />
      <div className="mx-auto flex min-h-dvh w-full max-w-[520px] flex-col justify-center gap-6 px-4 py-10">
        <div className="glass flex h-[72px] items-center justify-between rounded-xl px-6">
          <span className="flex min-w-0 items-center gap-3">
            <BrandMark name={brand} size={32} showName />
            {notice?.version ? (
              <bdi dir="ltr" className="text-xs text-muted">
                v{notice.version}
              </bdi>
            ) : null}
          </span>
          <ThemeToggle />
        </div>
        {!ready ? <CardPlaceholder /> : notice ? <NoticeCard notice={notice} /> : <CardMissing />}
        {notice?.footer ? <p className="text-center text-xs leading-6 text-muted">{notice.footer}</p> : null}
      </div>
    </>
  );
}
