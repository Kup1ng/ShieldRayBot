"use client";

import { Button, Chip } from "@heroui/react";

import { IconTile } from "@/components/ui/IconTile";
import { ScreenTitle } from "@/components/ui/ScreenTitle";
import { Icon } from "@/icons/Icon";

import { faId, formatDayTime, money, num } from "../../core/format";
import { ACTIVITY_MAX, currentActivityLimit, growActivity, invalidateResource, useResource } from "../../state/resources";
import { useMini } from "../../state/store";
import { ActionButton } from "../../ui/ActionButton";
import { EmptyState, Settled } from "../../ui/ScreenState";
import { badgeText } from "../../ui/countBadge";
import { useSupportAction } from "../support/useSupportAction";
import { openGiftCode } from "./gift";
import { openReceipt } from "./receipt";
import { TopupFlow } from "./TopupFlow";
import { TOPUP_STEP, openTopup } from "./topup";
import type { ActivityItem, ActivityPayload, RecentTopup, TopupOptions } from "./types";
import { useHomeScreenShortcut } from "./useHomeScreenShortcut";

/** The purple hero card: balance, whether wallet payment is on, top-up and gift code. */
function WalletCard() {
  const mini = useMini();
  const { customer, features, can, go } = mini;
  // Points show only where the shop (or the platform) runs a club; the row opens it when its section is open.
  const showPoints = Boolean(customer?.loyalty_enabled);
  return (
    <section
      aria-label="کیف پول"
      className="relative flex flex-col gap-4 overflow-hidden rounded-xl bg-gradient-to-br from-[var(--tile-purple)] to-[oklch(42%_0.2_300)] p-5 text-white shadow-[var(--raised-shadow)]"
    >
      <span aria-hidden className="absolute -start-12 -top-16 size-48 rounded-full bg-white/10" />
      <div className="relative flex items-center justify-between gap-3">
        <span className="flex items-center gap-2 text-sm text-white/85">
          <Icon name="solar:wallet-bold" size={20} />
          موجودی کیف پول
        </span>
        <span className="rounded-full bg-white/18 px-2.5 py-0.5 text-xs font-medium">{customer?.wallet_pay_enabled ? "پرداخت فعال" : "فقط مشاهده"}</span>
      </div>
      <p className="num relative text-3xl font-bold">
        <bdi>{money(customer?.wallet)}</bdi>
      </p>
      {showPoints ? <PointsRow points={customer?.points} onOpen={can("club") ? () => go("club") : null} /> : null}
      {features.topup || features.gift ? (
        <div className="relative flex gap-3">
          {features.topup ? (
            // «افزایش» alone: the card already says «موجودی», and both buttons must fit side by side on a small phone.
            <Button
              aria-label="افزایش موجودی"
              className="!h-11 min-w-0 flex-1 !rounded-lg !border-transparent !bg-white !text-[var(--eclipse)]"
              onPress={() => openTopup(mini)}
            >
              <Icon name="solar:add-circle-linear" size={20} />
              افزایش
            </Button>
          ) : null}
          {features.gift ? (
            <Button className="!h-11 min-w-0 flex-1 !rounded-lg !border-white/30 !bg-white/12 !text-white" variant="secondary" onPress={() => openGiftCode(mini)}>
              <Icon name="solar:ticket-sale-bold" size={20} />
              کد هدیه
            </Button>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

/** «۱۵۰۰ امتیاز» under the balance; a link to the club when the club is open. */
function PointsRow({ points, onOpen }: { points: unknown; onOpen: (() => void) | null }) {
  const content = (
    <>
      <Icon name="solar:gift-bold" size={18} />
      <span className="num">
        <bdi>{num(points)}</bdi> امتیاز
      </span>
      {onOpen ? <Icon name="solar:alt-arrow-left-linear" size={16} className="text-white/70" /> : null}
    </>
  );
  const box = "relative flex w-fit items-center gap-2 rounded-full bg-white/15 px-3 py-1 text-sm text-white";
  if (!onOpen) return <p className={box}>{content}</p>;
  return (
    <Button variant="ghost" onPress={onOpen} aria-label={`${num(points)} امتیاز، باشگاه`} className={`${box} !h-auto !min-w-0 !border-transparent`}>
      {content}
    </Button>
  );
}

const TOPUP_STATUS_COLOR: Record<string, "success" | "danger"> = { approved: "success", rejected: "danger" };

function RecentTopups() {
  const mini = useMini();
  const topups = useResource<TopupOptions>("topup", mini.features.topup);
  if (!mini.features.topup || topups.status !== "ready") return null;
  const rows: RecentTopup[] = topups.data.recent ?? [];
  if (!rows.length) return null;
  return (
    <section aria-labelledby="account-topups" className="flex flex-col gap-3">
      <h2 id="account-topups" className="text-base font-semibold text-foreground">
        شارژهای اخیر
      </h2>
      {rows.map((row) => (
        <div key={row.id} className="inset-tile flex min-h-12 items-center gap-2 rounded-lg p-2 pe-3">
          <IconTile icon="solar:wallet-money-bold" tone="orange" />
          <div className="min-w-0 flex-1">
            <p className="num text-sm font-semibold text-foreground">
              <bdi>{money(row.amount)}</bdi>
            </p>
            <p className="text-xs text-muted">{formatDayTime(row.created_at)}</p>
          </div>
          {row.waiting_receipt ? (
            <Button size="sm" className="!rounded-lg" onPress={() => openReceipt(mini, Number(row.id) || 0)}>
              ارسال رسید
            </Button>
          ) : (
            <Chip size="sm" variant="soft" color={TOPUP_STATUS_COLOR[row.status] ?? "warning"}>
              <Chip.Label>{row.status_fa}</Chip.Label>
            </Chip>
          )}
        </div>
      ))}
    </section>
  );
}

/** The server writes order and payment numbers with English digits («خرید سفارش #1342»); they read as numbers. */
function reasonText(reason: string | undefined): string {
  return (reason || "").replace(/#(\d+)/g, (_, id: string) => `#${faId(id)}`) || "—";
}

function ActivityRow({ item }: { item: ActivityItem }) {
  const amount = Number(item.amount) || 0;
  const plus = amount >= 0;
  return (
    <div className="inset-tile flex min-h-12 items-center gap-2 rounded-lg p-2 pe-3">
      <IconTile icon={plus ? "solar:arrow-down-linear" : "solar:arrow-up-linear"} tone={plus ? "green" : "red"} />
      {/* The reason has the whole first line (beside the amount it was cut to «خرید سفارش #42…»); the date and the amount share the second. */}
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <p className="min-w-0 truncate text-sm text-foreground">{reasonText(item.reason)}</p>
        <div className="flex items-center justify-between gap-2">
          <span className="min-w-0 truncate text-xs text-muted">{formatDayTime(item.created_at)}</span>
          <span className={`num shrink-0 text-sm font-semibold ${plus ? "text-success" : "text-danger"}`}>
            <span className="sr-only">{amount < 0 ? "برداشت" : "واریز"} </span>
            <span aria-hidden>{amount > 0 ? "+" : amount < 0 ? "−" : ""}</span>
            <bdi>{money(Math.abs(amount))}</bdi>
          </span>
        </div>
      </div>
    </div>
  );
}

function ActivityList() {
  const activity = useResource<ActivityPayload>("activity");
  return (
    <section aria-labelledby="account-activity" className="flex flex-col gap-3">
      <h2 id="account-activity" className="text-base font-semibold text-foreground">
        تراکنش‌ها
      </h2>
      <Settled resource={activity} onRetry={() => invalidateResource("activity")}>
        {(data) => {
          const items = data.items ?? [];
          if (!items.length) return <EmptyState icon="solar:bill-list-linear" title="هنوز تراکنشی ندارید." />;
          const limit = currentActivityLimit();
          const canMore = limit < ACTIVITY_MAX && items.length >= limit;
          return (
            <>
              {items.map((item, i) => (
                <ActivityRow key={`${item.created_at ?? ""}:${i}`} item={item} />
              ))}
              {canMore ? (
                <ActionButton tone="neutral" icon="solar:alt-arrow-down-linear" fullWidth onPress={growActivity}>
                  تراکنش‌های بیشتر
                </ActionButton>
              ) : null}
            </>
          );
        }}
      </Settled>
    </section>
  );
}

type AccountLink = { key: string; icon: string; tone: "blue" | "pink" | "green"; label: string; badge: string; onPress: () => void };

/** Support, the club (each with its unread count) and the home-screen shortcut: the account's shortcuts. */
function AccountLinks() {
  const { can, go, customer } = useMini();
  const openSupport = useSupportAction();
  const shortcut = useHomeScreenShortcut();
  const badges = customer?.badges ?? {};
  const links = [
    can("support") ? { key: "support", icon: "solar:headphones-round-linear", tone: "blue" as const, label: customer?.support_mode === "link" ? "پشتیبانی" : "پشتیبانی و تیکت‌ها", badge: badgeText(badges.support), onPress: openSupport } : null,
    can("club") ? { key: "club", icon: "solar:gift-bold", tone: "pink" as const, label: "امتیاز، دعوت و جوایز", badge: badgeText(badges.club), onPress: () => go("club") } : null,
    shortcut.available ? { key: "home-screen", icon: "solar:smartphone-2-linear", tone: "green" as const, label: "افزودن به صفحهٔ اصلی", badge: "", onPress: shortcut.add } : null,
  ].filter((item): item is AccountLink => Boolean(item));
  if (!links.length) return null;
  return (
    <nav aria-label="میانبرهای حساب" className="flex flex-col gap-3">
      {links.map((link) => (
        <Button
          key={link.key}
          variant="secondary"
          onPress={link.onPress}
          aria-label={link.badge ? `${link.label}، ${link.badge} مورد` : link.label}
          className="inset-tile !h-auto !w-full !justify-start !gap-3 !rounded-lg !p-2 !pe-3 text-start"
        >
          <IconTile icon={link.icon} tone={link.tone} />
          <span className="flex-1 text-sm font-medium text-foreground">{link.label}</span>
          {link.badge ? (
            <span aria-hidden className="min-w-5 rounded-full bg-danger px-1.5 text-center text-[11px] leading-5 font-semibold text-white">
              {link.badge}
            </span>
          ) : null}
          <Icon name="solar:alt-arrow-left-linear" size={18} className="text-muted" />
        </Button>
      ))}
    </nav>
  );
}

export function AccountScreen() {
  const { me, route, features, commerce } = useMini();
  // «افزایش موجودی» is a full-page flow of its own (Figma Add balance), reached by openTopup().
  if (route.then === TOPUP_STEP && features.topup && commerce) return <TopupFlow />;
  return (
    <>
      <div className="flex items-center justify-between gap-3">
        <ScreenTitle title="حساب و کیف پول" />
        {me.user?.name ? <span className="truncate text-sm text-muted">{me.user.name}</span> : null}
      </div>
      <WalletCard />
      <RecentTopups />
      <AccountLinks />
      <ActivityList />
    </>
  );
}
