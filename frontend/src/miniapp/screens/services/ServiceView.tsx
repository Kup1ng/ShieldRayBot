"use client";

import { Button, Tooltip } from "@heroui/react";
import type { ReactNode } from "react";

import { CopyGlyph, useCopyFeedback } from "@/components/ui/CopyFeedback";
import { IconTile } from "@/components/ui/IconTile";
import { InfoRow } from "@/components/ui/InfoRow";
import { Icon } from "@/icons/Icon";

import { faDigits, safeUrl } from "../../core/format";
import { ActionButton } from "../../ui/ActionButton";
import { TONE_TEXT, daysTone, type Tone } from "../../ui/status";
import { durationLabel, volumeLabel } from "../shop/planGroups";
import { ServiceDot, volumeTone } from "./ServiceDot";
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
  /** Sits attached under the card, as Figma's subscription-link strip («لینک اشتراک»). */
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
 * navy subscription-link band attached under it.
 */
export function ServiceHero({ service, onRenew, autoRenew, attached }: HeroProps) {
  return (
    // The blue card keeps all four corners and sits above the band, which starts behind its bottom
    // edge: the lower corners curve over navy and the top corners are the block's own.
    <div className="flex flex-col rounded-xl shadow-[var(--invoice-shadow)]">
      <section aria-label="خلاصهٔ سرویس" className="relative z-[1] flex flex-col gap-4 rounded-xl bg-[var(--invoice-blue)] p-5 text-white">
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

// Three 38px actions with a gap between them, so a thumb lands on the one it means, and the
// title still fits whole in the band of a 375px phone.
const LINK_ACTION = "!size-9 !min-w-9 !text-[var(--invoice-link)] hover:!bg-white/10";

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
 * «لینک اشتراک» with copy, QR and open, the navy band under the blue card: it starts one
 * corner radius behind the card so the card's lower corners curve over it. The link itself never
 * sits on screen (it is a credential).
 */
export function SubscriptionLinkRow({ service, showQr, onCopy, onOpen, onQr }: LinkRowProps) {
  if (!safeUrl(service.subscription_url)) return null;
  return (
    <div className="-mt-[var(--radius-xl)] flex items-center gap-2 rounded-b-xl bg-[var(--invoice-navy)] px-2 pb-2.5 pt-[calc(var(--radius-xl)+0.625rem)]">
      <IconTile icon="solar:link-round-bold" tone="blue" className="!bg-[var(--invoice-blue)]" />
      <span className="min-w-0 flex-1 truncate text-sm font-semibold text-white">لینک اشتراک</span>
      <div className="flex shrink-0 items-center gap-1.5">
        <CopyLinkAction onCopy={onCopy} />
        {showQr ? <IconAction label="QR کد اشتراک" icon="solar:qr-code-linear" onPress={onQr} /> : null}
        <IconAction label="باز کردن لینک" icon="solar:arrow-left-up-linear" onPress={onOpen} />
      </div>
    </div>
  );
}

/** A value in the warning or danger colour when its tone asks for one, else in the row's own colour. */
function toned(value: string, tone: Tone): ReactNode {
  return <span className={tone === "default" ? "" : TONE_TEXT[tone]}>{value}</span>;
}

/** Expiry and remaining volume as Figma "Tag-base" rows, each coloured as it runs out. */
export function ServiceInfoRows({ service }: { service: ServiceRow }) {
  const left = service.traffic_left && service.traffic_left !== "—" ? faDigits(service.traffic_left) : "";
  return (
    <>
      <InfoRow icon="solar:hourglass-bold" tone="yellow" label="تاریخ انقضا" value={toned(expireDateText(service), daysTone(service.expire_days))} />
      <InfoRow
        icon="solar:box-bold"
        tone="green"
        label="حجم باقی‌مانده"
        value={left ? toned(left, volumeTone(service.traffic_pct)) : "—"}
      />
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
