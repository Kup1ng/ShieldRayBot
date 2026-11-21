import { Icon } from "@/icons/Icon";

import { RingLoader } from "../RingLoader";

type ProcessingViewProps = {
  title?: string;
  description?: string;
};

/**
 * Figma "Loading": the turning ring with its glow and an info card under it, shown while a
 * receipt or payment is being checked. The ring is decorative; the card carries the live message.
 * As in the Figma frames, the card is an inset tile in light mode and sits straight on the card in
 * dark mode; its icon tile takes the ring's track colour in both.
 */
export function ProcessingView({ title = "در حال بررسی رسید تراکنش!", description = "ممکن است تا ۳۰ ثانیه طول بکشد" }: ProcessingViewProps) {
  return (
    <section className="my-auto flex flex-col items-center gap-14 py-10" aria-busy="true">
      <RingLoader />
      <div role="status" aria-live="polite" className="inset-tile flex w-full items-center gap-3 rounded-xl p-4 dark:bg-transparent">
        <span
          aria-hidden
          className="inline-flex size-12 shrink-0 items-center justify-center rounded-lg border border-border bg-[var(--ring-loader-track)] text-foreground/75"
        >
          <Icon name="solar:info-circle-bold" size={24} />
        </span>
        <div className="flex min-w-0 flex-col gap-0.5">
          <p className="text-sm font-medium text-foreground">{title}</p>
          <p className="text-xs text-muted">{description}</p>
        </div>
      </div>
    </section>
  );
}
