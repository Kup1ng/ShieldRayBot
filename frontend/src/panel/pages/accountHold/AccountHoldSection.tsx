"use client";

/** The «غیرفعال‌سازی کامل» section of a customer's or a reseller's screen: the hold's state and its action. */

import { Button } from "@heroui/react";
import { useState } from "react";

import { Icon } from "@/icons/Icon";

import { fa } from "../../core/format";
import { StatusChip } from "../../ui/Data";
import { GlassSection } from "../../ui/Page";
import { Notice } from "../../ui/States";
import { ReasonDialog, type ReasonRequest } from "../users/ReasonDialog";
import { DISABLE_LABEL, ENABLE_LABEL, disableRequest, enableHold, holdChip } from "./accountHold";
import type { HoldDetail, HoldKind, HoldPanel } from "./types";

type SectionProps = { kind: HoldKind; id: number; name: string; panel: HoldPanel; onDone: () => void };

const DESCRIPTIONS: Record<HoldKind, string> = {
  customer: "حساب و همهٔ سرویس‌های این مشتری را با هم خاموش می‌کند و با فعال‌سازی دوباره فقط همان‌ها را که خودش خاموش کرده روشن می‌کند.",
  shop: "نماینده، ربات فروشگاهش و همهٔ سرویس‌هایی که فروخته را با هم خاموش می‌کند و با فعال‌سازی دوباره فقط همان‌ها را که خودش خاموش کرده روشن می‌کند.",
};

function Count({ label, value }: { label: string; value: number }) {
  return (
    <div className="inset-tile flex flex-col gap-0.5 rounded-lg px-4 py-3">
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="num text-lg font-bold text-foreground">{fa(value)}</dd>
    </div>
  );
}

function HoldFacts({ hold }: { hold: HoldDetail }) {
  const chip = holdChip(hold.status);
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        {chip ? <StatusChip color={chip.color}>{chip.label}</StatusChip> : null}
        {hold.actor ? <span className="text-muted">توسط <bdi dir="auto">{hold.actor}</bdi></span> : null}
      </div>
      {hold.reason ? (
        <p className="text-sm" dir="auto">
          <span className="text-muted">علت: </span>
          {hold.reason}
        </p>
      ) : null}
      <dl className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Count label="خاموش‌شده با این کار" value={hold.turned_off} />
        <Count label="از قبل خاموش (روشن نمی‌شود)" value={hold.already_off} />
        <Count label="در انتظار پنل" value={hold.waiting} />
      </dl>
      {!hold.releasable ? <Notice tone="accent">این غیرفعال‌سازی را مالک یا فروشگاه دیگری انجام داده و از اینجا برداشته نمی‌شود.</Notice> : null}
    </div>
  );
}

export function AccountHoldSection({ kind, id, name, panel, onDone }: SectionProps) {
  const [request, setRequest] = useState<ReasonRequest | null>(null);
  const [pending, setPending] = useState(false);
  const target = { kind, id, name };
  const release = async () => {
    setPending(true);
    try {
      await enableHold(target, onDone);
    } finally {
      setPending(false);
    }
  };
  return (
    <GlassSection title={DISABLE_LABEL} description={DESCRIPTIONS[kind]}>
      {panel.hold ? <HoldFacts hold={panel.hold} /> : <p className="text-sm text-muted">فعال است؛ هیچ غیرفعال‌سازی باز نیست.</p>}
      {panel.ops.includes("disable") ? (
        <div>
          <Button variant="danger-soft" className="!h-12 !rounded-lg" onPress={() => setRequest(disableRequest(target, onDone))}>
            <Icon name="solar:lock-linear" size={20} />
            {DISABLE_LABEL}
          </Button>
        </div>
      ) : null}
      {panel.ops.includes("enable") ? (
        <div>
          <Button className="button--ink !h-12 !rounded-lg px-6 text-sm" isPending={pending} onPress={() => void release()}>
            <Icon name="solar:lock-unlocked-linear" size={20} />
            {ENABLE_LABEL}
          </Button>
        </div>
      ) : null}
      <ReasonDialog request={request} onClose={() => setRequest(null)} />
    </GlassSection>
  );
}
