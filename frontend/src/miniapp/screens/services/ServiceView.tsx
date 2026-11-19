"use client";

import { Button, Tooltip } from "@heroui/react";
import type { ReactNode } from "react";

import { CopyGlyph, useCopyFeedback } from "@/components/ui/CopyFeedback";
import { IconTile } from "@/components/ui/IconTile";
import { InfoRow } from "@/components/ui/InfoRow";
import { Icon } from "@/icons/Icon";

import { faDigits, safeUrl } from "../../core/format";
import { ActionButton } from "../../ui/ActionButton";
import { TONE_TEXT, daysTone } from "../../ui/status";
import { durationLabel, volumeLabel } from "../shop/planGroups";
import { ServiceDot } from "./ServiceDot";
import { expireDateText } from "./serviceFormat";
import type { ServiceRow } from "./types";

/** Figma "Service view" top row: a back button and the service name; the dot is the only status. */
export function ServiceHeader({ service, onBack }: { service: ServiceRow; onBack: () => void }) {
  return (
    <div className="flex items-center gap-3">
      <ActionButton tone="neutral" icon="solar:arrow-right-linear" onPress={onBack} className="shrink-0">
        بازگشت
      </ActionButton>
      <div className="inset-tile flex h-12 min-w-0 flex-1 items-center gap-2 rounded-lg px-3">
        <ServiceDot service={service} />
        <bdi className="ltr min-w-0 flex-1 truncate text-sm font-semibold text-foreground">{service.username || "—"}</bdi>
      </div>
    </div>
  );
}

/** One «label: value» line; the label never breaks, and a long value wraps after it. */
function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="break-words">
      <dt className="inline whitespace-nowrap">{label}: </dt>
      <dd className="inline-block max-w-full align-top font-medium">
        <bdi>{children}</bdi>
      </dd>
    </div>
  );
}

type HeroProps = {
  service: ServiceRow;
  onRenew?: () => void;
  autoRenew?: ReactNode;
  /** Sits attached under the card, as Figma's «مشاهده لینک اشتراک» strip. */
  attached?: ReactNode;
};

/** «نوع سرویس / زمان سرویس / حجم سرویس» of what was bought; a service without a plan shows dashes. */
function PlanFacts({ plan }: { plan: ServiceRow["plan"] }) {
  return (
    <dl className="flex flex-col gap-1 text-xs leading-5 text-white/90">
      <Fact label="نوع">{plan ? plan.category || plan.name || "—" : "—"}</Fact>
      <Fact label="زمان">{plan ? durationLabel(plan.days) : "—"}</Fact>
      <Fact label="حجم">{plan ? volumeLabel(plan.gb) : "—"}</Fact>
    </dl>
  );
}

/**
 * Figma "Service view": the blue «سرویس فعلی» card (the invoice colour) with what was bought, the
 * white «تمدید سرویس» button beside it, «تمدید خودکار» as a row at the bottom of the card, and the
 * subscription-link strip as the bottom band of the same card.
 */
export function ServiceHero({ service, onRenew, autoRenew, attached }: HeroProps) {
  return (
    // One card: the blue part and the link strip share the outer corners, so no corner gap shows.
    <div className="flex flex-col overflow-hidden rounded-xl shadow-[0_24px_48px_-12px_rgb(31_107_255/0.45)]">
      <section aria-label="خلاصهٔ سرویس" className="flex flex-col gap-4 bg-[var(--invoice-blue)] p-5 text-white">
        <div className="flex items-center gap-3">
          <div className="flex min-w-0 flex-1 flex-col gap-2">
            <h2 className="text-lg font-bold">سرویس فعلی</h2>
            <PlanFacts plan={service.plan} />
          </div>
          {onRenew ? (
            <Button
              variant="secondary"
              onPress={onRenew}
              className="!h-12 shrink-0 !rounded-lg !border-transparent !bg-white px-4 text-sm font-medium !text-[var(--eclipse)] dark:!bg-[var(--eclipse)] dark:!text-white"
            >
              تمدید سرویس
            </Button>
          ) : null}
        </div>
        {autoRenew ? <div className="rounded-lg bg-white/14 px-3">{autoRenew}</div> : null}
      </section>
      {attached}
    </div>
  );
}

// Three actions share the strip with the title on a 375px phone, so each stays a 32px square.
const LINK_ACTION = "!size-8 !min-w-8";

function IconAction({ label, icon, onPress }: { label: string; icon: string; onPress: () => void }) {
  return (
    <Tooltip delay={600}>
      <Button isIconOnly size="sm" variant="ghost" aria-label={label} onPress={onPress} className={LINK_ACTION}>
        <Icon name={icon} size={20} />
      </Button>
      <Tooltip.Content>
        <p>{label}</p>
      </Tooltip.Content>
    </Tooltip>
  );
}

function CopyLinkAction({ onCopy }: { onCopy: (copy: (text: unknown) => Promise<boolean>) => void }) {
  const { copied, copy } = useCopyFeedback();
  return (
    <Tooltip delay={600}>
      <Button isIconOnly size="sm" variant="ghost" aria-label="کپی لینک" onPress={() => onCopy(copy)} className={LINK_ACTION}>
        <CopyGlyph copied={copied} size={20} />
      </Button>
      <Tooltip.Content>
        <p>{copied ? "کپی شد" : "کپی لینک"}</p>
      </Tooltip.Content>
    </Tooltip>
  );
}

type LinkRowProps = {
  service: ServiceRow;
  showQr: boolean;
  /** Receives the copier that shows the check mark, so the screen decides what is copied. */
  onCopy: (copy: (text: unknown) => Promise<boolean>) => void;
  onOpen: () => void;
  onQr: () => void;
};

/**
 * «مشاهده لینک اشتراک» with copy, QR and open, tucked under the blue card (its top hides behind
 * the card); the link itself never sits on screen (it is a credential).
 */
export function SubscriptionLinkRow({ service, showQr, onCopy, onOpen, onQr }: LinkRowProps) {
  if (!safeUrl(service.subscription_url)) return null;
  return (
    <div className="flex min-h-14 items-center gap-2 bg-[color-mix(in_oklab,var(--invoice-blue)_14%,var(--surface))] p-2">
      <IconTile icon="solar:link-round-bold" tone="blue" />
      <span className="min-w-0 flex-1 truncate text-sm font-semibold text-foreground">مشاهده لینک اشتراک</span>
      <div className="flex shrink-0 items-center gap-0.5">
        <CopyLinkAction onCopy={onCopy} />
        {showQr ? <IconAction label="QR کد اشتراک" icon="solar:qr-code-linear" onPress={onQr} /> : null}
        <IconAction label="باز کردن لینک" icon="solar:arrow-left-up-linear" onPress={onOpen} />
      </div>
    </div>
  );
}

/** Expiry and remaining volume as Figma "Tag-base" rows. */
export function ServiceInfoRows({ service }: { service: ServiceRow }) {
  const left = service.traffic_left && service.traffic_left !== "—" ? faDigits(service.traffic_left) : "";
  const tone = daysTone(service.expire_days);
  return (
    <>
      <InfoRow
        icon="solar:hourglass-bold"
        tone="yellow"
        label="تاریخ انقضا"
        value={<span className={tone === "default" ? "" : TONE_TEXT[tone]}>{expireDateText(service)}</span>}
      />
      <InfoRow icon="solar:box-bold" tone="green" label="حجم باقی‌مانده" value={left || "—"} />
    </>
  );
}

/** The panel could not be read: the figures above may be stale, and the customer can ask again. */
export function ServiceInfoNotice({ service, onRetry, retrying }: { service: ServiceRow; onRetry: () => void; retrying: boolean }) {
  if (!service.error) return null;
  return (
    <div role="status" className="flex items-center gap-3 rounded-lg bg-danger/10 p-3">
      <Icon name="solar:danger-triangle-bold" size={22} className="shrink-0 text-danger" />
      <p className="min-w-0 flex-1 text-xs leading-5 text-foreground/80">
        {service.error_message || "دریافت اطلاعات سرویس ناموفق بود؛ دوباره تلاش کنید."}
      </p>
      <Button size="sm" variant="secondary" className="!rounded-lg" onPress={onRetry} isPending={retrying}>
        تلاش دوباره
      </Button>
    </div>
  );
}
