"use client";

/**
 * A guide's image tutorial (one step at a time in a fixed frame, with back and next, swipe and the
 * arrow keys) and its video tutorials (each in the browser's own player). The media come from the
 * server's signed same-origin links, already checked by `guideMedia`.
 */

import { Button } from "@heroui/react";
import { useRef, useState, type KeyboardEvent, type PointerEvent } from "react";

import { Icon } from "@/icons/Icon";

import { num } from "../../core/format";
import { ActionButton } from "../../ui/ActionButton";
import { RingLoader } from "../../ui/RingLoader";
import { clampStep, stepForKey, stepLabel, swipeStep, type GuideStep, type GuideVideo } from "./guideMedia";

type LoadState = "loading" | "ready" | "error";

/** A round, glassy arrow over the picture: readable on light and dark steps alike; a step that cannot be reached fades. */
const OVERLAY_BUTTON =
  "!absolute top-1/2 !size-10 !min-w-10 -translate-y-1/2 !rounded-full !border-0 !bg-black/45 !text-white backdrop-blur-sm data-[disabled=true]:!opacity-30";

/** The Mini App is right-to-left (`<html dir="rtl">`) unless an element around the slideshow says otherwise. */
function isRtl(element: HTMLElement | null): boolean {
  return (element?.closest("[dir]")?.getAttribute("dir") ?? "rtl").toLowerCase() !== "ltr";
}

function MediaFailed({ text, onRetry }: { text: string; onRetry: () => void }) {
  return (
    <div role="alert" className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-4 text-center">
      <Icon name="solar:gallery-remove-linear" size={24} className="text-danger" />
      <p className="text-sm text-foreground/80">{text}</p>
      <ActionButton tone="neutral" size="md" icon="solar:refresh-linear" onPress={onRetry}>
        تلاش دوباره
      </ActionButton>
    </div>
  );
}

function MediaLoading({ label }: { label: string }) {
  return (
    <div role="status" className="pointer-events-none absolute inset-0 flex items-center justify-center">
      <RingLoader size={40} glow={false} />
      <span className="sr-only">{label}</span>
    </div>
  );
}

function StepImage({ step, index, count, active, state, onState }: { step: GuideStep; index: number; count: number; active: boolean; state: LoadState; onState: (state: LoadState) => void }) {
  return (
    <img
      src={step.src}
      alt={step.caption || stepLabel(index, count)}
      draggable={false}
      decoding="async"
      // A cached image may finish before React listens; read its state once it is in the page.
      ref={(img) => {
        if (img?.complete && img.naturalWidth > 0 && state === "loading") onState("ready");
      }}
      onLoad={() => onState("ready")}
      onError={() => onState("error")}
      aria-hidden={!active}
      className={`absolute inset-0 size-full select-none object-contain transition-opacity duration-300 motion-reduce:transition-none ${active && state === "ready" ? "opacity-100" : "opacity-0"}`}
    />
  );
}

/** The step slideshow; steps load as the reader reaches them, and a step that failed can be retried. */
export function GuideSlides({ steps }: { steps: GuideStep[] }) {
  const count = steps.length;
  const [index, setIndex] = useState(0);
  // Steps up to here have an <img>: the current one, the next one, and every one already seen.
  const [reach, setReach] = useState(1);
  const [states, setStates] = useState<Record<string, LoadState>>({});
  const [attempts, setAttempts] = useState<Record<string, number>>({});
  const frame = useRef<HTMLDivElement>(null);
  const start = useRef<{ x: number; y: number } | null>(null);

  const current = clampStep(index, count);
  const step = steps[current];
  if (!step) return null;
  const stateOf = (id: string): LoadState => states[id] ?? "loading";
  const setState = (id: string, next: LoadState) => setStates((prev) => (prev[id] === next ? prev : { ...prev, [id]: next }));
  const go = (target: number) => {
    const next = clampStep(target, count);
    setIndex(next);
    setReach((prev) => Math.max(prev, next + 1));
  };
  const retry = (id: string) => {
    setState(id, "loading");
    setAttempts((prev) => ({ ...prev, [id]: (prev[id] ?? 0) + 1 }));
  };
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const target = stepForKey(event.key, current, count, isRtl(frame.current));
    if (target === null) return;
    event.preventDefault();
    go(target);
  };
  const onPointerDown = (event: PointerEvent<HTMLDivElement>) => {
    start.current = { x: event.clientX, y: event.clientY };
  };
  const onPointerUp = (event: PointerEvent<HTMLDivElement>) => {
    const from = start.current;
    start.current = null;
    if (!from) return;
    const direction = swipeStep(event.clientX - from.x, event.clientY - from.y, isRtl(frame.current));
    if (direction) go(current + direction);
  };
  const label = stepLabel(current, count);
  const state = stateOf(step.id);

  return (
    <section aria-roledescription="carousel" aria-label="آموزش تصویری" className="flex flex-col gap-3">
      <h4 className="text-sm font-semibold text-foreground">آموزش تصویری</h4>
      <div
        ref={frame}
        role="group"
        aria-roledescription="slide"
        aria-label={label}
        tabIndex={0}
        onKeyDown={onKeyDown}
        onPointerDown={onPointerDown}
        onPointerUp={onPointerUp}
        onPointerCancel={() => {
          start.current = null;
        }}
        // At most half the phone's height, so the step's text and the next section stay in view.
        className="inset-tile relative aspect-[3/4] max-h-[50dvh] w-full touch-pan-y overflow-hidden rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-focus"
      >
        {steps.slice(0, Math.max(reach, current + 1) + 1).map((item, i) => (
          <StepImage
            key={`${item.id}:${attempts[item.id] ?? 0}`}
            step={item}
            index={i}
            count={count}
            active={i === current}
            state={stateOf(item.id)}
            onState={(next) => setState(item.id, next)}
          />
        ))}
        {state === "loading" ? <MediaLoading label={`در حال بارگذاری ${label}`} /> : null}
        {state === "error" ? <MediaFailed text="تصویر این مرحله بارگذاری نشد." onRetry={() => retry(step.id)} /> : null}
        {/* Back and next sit on the picture's sides and the counter on its bottom edge, so they are always in view with it. */}
        <Button isIconOnly aria-label="مرحلهٔ قبل" isDisabled={current === 0} onPress={() => go(current - 1)} className={`${OVERLAY_BUTTON} start-2`}>
          <Icon name="solar:alt-arrow-right-linear" size={20} />
        </Button>
        <Button isIconOnly aria-label="مرحلهٔ بعد" isDisabled={current === count - 1} onPress={() => go(current + 1)} className={`${OVERLAY_BUTTON} end-2`}>
          <Icon name="solar:alt-arrow-left-linear" size={20} />
        </Button>
        <span aria-live="polite" className="num absolute bottom-2 left-1/2 -translate-x-1/2 rounded-full bg-black/55 px-3 py-1 text-xs font-medium whitespace-nowrap text-white backdrop-blur-sm">
          {label}
        </span>
      </div>
      {step.caption ? <p className="text-sm leading-7 text-foreground/90">{step.caption}</p> : null}
    </section>
  );
}

function VideoPlayer({ video, index }: { video: GuideVideo; index: number }) {
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const name = video.title || `ویدیوی ${num(index + 1)}`;
  return (
    <figure className="m-0 flex flex-col gap-2">
      {video.title ? <figcaption className="text-sm font-medium text-foreground">{video.title}</figcaption> : null}
      <div className="inset-tile relative aspect-video w-full overflow-hidden rounded-lg">
        {failed ? (
          <MediaFailed
            text="این ویدیو پخش نشد."
            onRetry={() => {
              setFailed(false);
              setAttempt((n) => n + 1);
            }}
          />
        ) : (
          <video
            key={attempt}
            // «#t=0.1» makes the player show the first frame before it is played, instead of a black box.
            src={`${video.src}#t=0.1`}
            controls
            playsInline
            preload="metadata"
            aria-label={name}
            onError={() => setFailed(true)}
            className="size-full object-contain"
          />
        )}
      </div>
    </figure>
  );
}

/** The guide's videos, each in the browser's own player (it fetches only what is played or sought). */
export function GuideVideos({ videos }: { videos: GuideVideo[] }) {
  if (!videos.length) return null;
  return (
    <section aria-label="آموزش ویدیویی" className="flex flex-col gap-3">
      <h4 className="text-sm font-semibold text-foreground">آموزش ویدیویی</h4>
      {videos.map((video, index) => (
        <VideoPlayer key={video.id} video={video} index={index} />
      ))}
    </section>
  );
}
