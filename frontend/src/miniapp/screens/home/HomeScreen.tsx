"use client";

import { Button } from "@heroui/react";

import { CopyButton } from "@/components/ui/CopyFeedback";
import { IconTile } from "@/components/ui/IconTile";
import { InfoRow } from "@/components/ui/InfoRow";
import { Icon } from "@/icons/Icon";

import { money, num } from "../../core/format";
import { useResource } from "../../state/resources";
import { useMini } from "../../state/store";
import { ActionButton } from "../../ui/ActionButton";
import { type Club } from "../club/clubKit";
import { openTopup } from "../account/topup";
import { AdminHome } from "../ops/AdminHome";
import { ShopPeek } from "../ops/ShopPeek";
import { ImportOfferCard } from "../serviceImport/ImportOfferCard";
import { useSupportAction } from "../support/useSupportAction";
import { ProfileAvatar } from "./ProfileAvatar";

/** Figma dashboard: the large round avatar (Telegram photo or initial). The name stays for screen readers and the shop's caption sits under it. */
function ProfileHeader() {
  const { me } = useMini();
  const name = me.user?.name || "";
  const tagline = typeof me.brand?.tagline === "string" ? me.brand.tagline.trim() : "";
  return (
    <header className="flex flex-col items-center gap-3 pt-1 text-center">
      <h1 className="sr-only">{name ? `سلام، ${name}` : "سلام"}</h1>
      <ProfileAvatar userId={Number(me.user?.id) || 0} name={name} />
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

/** The green «افزایش ⊕» pill of the balance row (the plus at the end, on the left), or its icon alone. */
function TopupButton({ onPress, iconOnly = false }: { onPress: () => void; iconOnly?: boolean }) {
  return (
    <Button
      size="sm"
      isIconOnly={iconOnly}
      aria-label="افزایش موجودی"
      className={`!h-8 !rounded-lg !border-transparent !bg-[var(--tile-green)] !text-white ${iconOnly ? "!size-8 !min-w-8" : "!gap-1 !px-2"}`}
      onPress={onPress}
    >
      {iconOnly ? null : "افزایش"}
      <Icon name="solar:add-circle-linear" size={18} />
    </Button>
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
          // An identifier, so English digits on screen and in the copy, like a username or a code.
          value={<span className="ltr num">{String(me.user.id)}</span>}
          action={<HomeCopyButton label="شناسه" value={String(me.user.id)} onFail={() => notify("کپی انجام نشد", "err")} />}
        />
        <InviteRow />
        <InfoRow
          icon="solar:wallet-bold"
          tone="green"
          label="موجودی"
          value={<span className="num">{money(customer?.wallet)}</span>}
          // The balance always keeps one line; once it would touch the pill, the pill gives way to its icon.
          action={features.topup ? <TopupButton onPress={() => openTopup(mini)} /> : undefined}
          compactAction={features.topup ? <TopupButton iconOnly onPress={() => openTopup(mini)} /> : undefined}
        />
      </section>

      <section aria-label="کارهای اصلی" className="flex flex-col gap-4">
        <div className="flex gap-4">
          {features.shop ? (
            <ActionButton tone="accent" icon="solar:cart-large-2-linear" className="min-w-0 flex-1 !px-3" onPress={() => go("shop")}>
              خرید سرویس
            </ActionButton>
          ) : null}
          <ActionButton tone="yellow" icon="solar:crown-linear" className="min-w-0 flex-1 !px-3" onPress={() => go("services")}>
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
