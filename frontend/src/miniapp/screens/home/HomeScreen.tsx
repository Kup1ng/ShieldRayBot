"use client";

import { Button } from "@heroui/react";

import { CopyButton } from "@/components/ui/CopyFeedback";
import { IconTile } from "@/components/ui/IconTile";
import { InfoRow } from "@/components/ui/InfoRow";
import { Icon } from "@/icons/Icon";

import { faId, money, num } from "../../core/format";
import { useResource } from "../../state/resources";
import { useMini } from "../../state/store";
import { ActionButton } from "../../ui/ActionButton";
import { type Club } from "../club/clubKit";
import { openTopup } from "../account/topup";
import { AdminHome } from "../ops/AdminHome";
import { ShopPeek } from "../ops/ShopPeek";
import { ImportOfferCard } from "../serviceImport/ImportOfferCard";
import { useSupportAction } from "../support/useSupportAction";

/** Figma dashboard: the large round avatar. The name stays for screen readers and the shop's caption sits under it. */
function ProfileHeader() {
  const { me } = useMini();
  const name = me.user?.name || "";
  const tagline = typeof me.brand?.tagline === "string" ? me.brand.tagline.trim() : "";
  return (
    <header className="flex flex-col items-center gap-3 pt-1 text-center">
      <h1 className="sr-only">{name ? `سلام، ${name}` : "سلام"}</h1>
      <span
        aria-hidden
        className="flex aspect-square w-[min(100%,16rem)] items-end justify-center overflow-hidden rounded-full border-2 border-border bg-foreground/10 text-foreground/55"
      >
        <Icon name="solar:user-bold" size={200} className="!size-[78%] translate-y-[4%]" />
      </span>
      {tagline ? <p className="text-xs text-muted">{tagline}</p> : null}
    </header>
  );
}

/** «کد دعوت» row: only while the club section is open and the server gave this person a code. */
function InviteRow() {
  const { can, notify } = useMini();
  const club = useResource<{ club: Club }>("club", can("club"));
  const code = club.status === "ready" ? club.data.club?.referral?.code : "";
  if (!code) return null;
  return (
    <InfoRow
      icon="solar:ticket-bold"
      tone="yellow"
      label="کد دعوت"
      value={<span className="ltr num">{code}</span>}
      action={<HomeCopyButton label="کد دعوت" value={code} onFail={() => notify("کپی انجام نشد", "err")} />}
    />
  );
}

function HomeCopyButton({ label, value, onFail }: { label: string; value: string; onFail: () => void }) {
  return <CopyButton value={value} label={`کپی ${label}`} iconSize={22} onFail={onFail} />;
}

function NoticeBanner({ text }: { text?: string }) {
  const s = String(text || "").trim();
  if (!s) return null;
  return (
    <section aria-label="اطلاعیهٔ فروشگاه" className="flex items-start gap-3 rounded-lg bg-accent-soft p-3">
      <IconTile icon="solar:bell-bold" tone="purple" />
      <div className="min-w-0 flex-1">
        <p className="text-xs text-accent-soft-foreground">اطلاعیهٔ فروشگاه</p>
        <p className="text-sm font-medium whitespace-pre-line text-foreground">{s}</p>
      </div>
    </section>
  );
}

function CustomerHome() {
  const mini = useMini();
  const { me, customer, features, can, persona, go, notify } = mini;
  const badges = customer?.badges ?? {};
  const openSupport = useSupportAction();

  return (
    <>
      <ProfileHeader />

      <section aria-label="حساب" className="flex flex-col gap-3">
        <InfoRow
          icon="solar:user-bold"
          tone="blue"
          label="شناسه حساب"
          value={<span className="ltr num">{faId(me.user.id)}</span>}
          action={<HomeCopyButton label="شناسه" value={String(me.user.id)} onFail={() => notify("کپی انجام نشد", "err")} />}
        />
        <InviteRow />
        <InfoRow
          icon="solar:wallet-bold"
          tone="green"
          label="موجودی"
          value={<span className="num">{money(customer?.wallet)}</span>}
          action={
            features.topup ? (
              // Icon-only, like the copy buttons above it: a worded pill left the balance too little room on a small phone.
              <Button
                isIconOnly
                size="sm"
                aria-label="افزایش موجودی"
                className="!size-8 !min-w-8 !rounded-lg !border-transparent !bg-[var(--tile-green)] !text-white"
                onPress={() => openTopup(mini)}
              >
                <Icon name="solar:add-circle-linear" size={20} />
              </Button>
            ) : undefined
          }
        />
      </section>

      <section aria-label="کارهای اصلی" className="flex flex-col gap-4">
        <div className="flex gap-4">
          {features.shop ? (
            <ActionButton tone="accent" icon="solar:cart-large-2-linear" className="flex-1" onPress={() => go("shop")}>
              خرید سرویس
            </ActionButton>
          ) : null}
          <ActionButton tone="yellow" icon="solar:crown-linear" className="flex-1" onPress={() => go("services")}>
            سرویس‌ها
          </ActionButton>
        </div>
        {can("support") ? (
          <ActionButton tone="neutral" icon="solar:headphones-round-linear" fullWidth className="!h-14" onPress={openSupport}>
            پشتیبانی
            {badges.support ? <span className="num text-danger">({num(badges.support)})</span> : null}
          </ActionButton>
        ) : null}
      </section>

      <ImportOfferCard />

      <NoticeBanner text={me.brand?.notice} />

      {persona === "reseller" ? <ShopPeek /> : null}
    </>
  );
}

export function HomeScreen() {
  const { persona, commerce } = useMini();
  if (persona === "admin" || !commerce) return <AdminHome />;
  return <CustomerHome />;
}
