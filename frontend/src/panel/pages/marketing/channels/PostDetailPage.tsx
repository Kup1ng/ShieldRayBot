"use client";

/** One post: what it says, what it brought, its buttons, and cancelling or forgetting it. */

import { Button } from "@heroui/react";
import { useState } from "react";

import { Icon } from "@/icons/Icon";

import { run } from "../../../core/actions";
import { useJson } from "../../../core/data";
import { fa, formatDateTime } from "../../../core/format";
import { PanelShell } from "../../../layout/PanelShell";
import { Ltr, RowMenu, StatusChip, type MenuAction } from "../../../ui/Data";
import { SubmitButton } from "../../../ui/Fields";
import { GlassSection, PageHeader, StatTile } from "../../../ui/Page";
import { ErrorBlock, Loadable, LoadingBlock, Notice } from "../../../ui/States";
import { ButtonEditor } from "../../messageButtons/ButtonEditor";
import { rowsFromPreset, targetLabel } from "../../messageButtons/buttonRows";
import type { ButtonRow } from "../../messageButtons/types";
import { buildRowsForm, leaveWith, POST_CHIP, postDataPath, safeWebUrl } from "./channels";
import type { PostDetail, PostDetailData } from "./types";
import { useChannelFlash, useChannelRoute } from "./useChannelRoute";

type BodyProps = { data: PostDetailData; reload: () => void };

function PostSection({ post }: { post: PostDetail }) {
  return (
    <GlassSection title="پست" description={post.channel_title ? `در کانال «${post.channel_title}»` : undefined}>
      <div className="flex flex-wrap items-center gap-2">
        <StatusChip color={POST_CHIP[post.status] ?? "default"}>{post.status_label}</StatusChip>
        <StatusChip color="default">{post.kind_label}</StatusChip>
        {post.media_label ? <StatusChip color="default">{post.media_label}</StatusChip> : null}
        {post.forwarded ? <StatusChip color="default">ارسال با فوروارد</StatusChip> : null}
        {post.scheduled_for ? <StatusChip color="default">{`زمان‌بندی: ${post.scheduled_for}`}</StatusChip> : null}
      </div>
      {post.error_message ? <Notice tone={post.status === "failed" ? "danger" : "warning"}>{post.error_message}</Notice> : null}
      <p className="inset-tile rounded-lg p-4 text-sm leading-7 break-words whitespace-pre-wrap" dir="auto">
        {post.text || "—"}
      </p>
      <p className="text-xs text-muted">
        ساخته‌شده: <Ltr>{formatDateTime(post.created_at)}</Ltr>
        {post.sent_at ? <> · منتشرشده: <Ltr>{formatDateTime(post.sent_at)}</Ltr></> : null}
      </p>
    </GlassSection>
  );
}

function StatsSection({ post }: { post: PostDetail }) {
  const { stats } = post;
  return (
    <GlassSection title="آمار پست" description="کسانی که از این پست وارد ربات شدند یا دکمه‌اش را لمس کردند.">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <StatTile icon="solar:users-group-rounded-bold" tone="blue" label="بازدیدکننده" value={fa(stats.visitors)} />
        <StatTile icon="solar:user-plus-bold" tone="green" label="کاربر تازه" value={fa(stats.new_people)} />
        <StatTile icon="solar:bag-4-bold" tone="purple" label="خریدار" value={fa(stats.buyers)} />
        <StatTile icon="solar:cart-large-2-bold" tone="orange" label="سفارش" value={fa(stats.orders)} />
        <StatTile icon="solar:link-round-bold" tone="teal" label="لمس دکمه" value={fa(stats.taps)} />
        <StatTile icon="solar:users-group-rounded-bold" tone="yellow" label="لمس‌کننده" value={fa(stats.tappers)} />
      </div>
    </GlassSection>
  );
}

function ButtonList({ data }: { data: PostDetailData }) {
  const { post } = data;
  if (post.buttons.length === 0) return <p className="text-sm text-muted">این پست دکمه ندارد.</p>;
  return (
    <ul aria-label="دکمه‌های پست" className="flex flex-wrap gap-2">
      {post.buttons.map((button, index) => (
        <li key={index} className="inset-tile rounded-lg px-3 py-1.5 text-sm" dir="auto">
          {button.label || targetLabel(data.button_target_groups, button.target) || "—"}
        </li>
      ))}
    </ul>
  );
}

function ButtonsSection({ data, reload }: BodyProps) {
  const { post } = data;
  const [rows, setRows] = useState<ButtonRow[]>(() => rowsFromPreset({ id: 0, name: "", buttons: post.buttons }, data.button_max));
  const [pending, setPending] = useState(false);
  const base = `${data.page_path}/posts/${post.id}`;
  const save = async () => {
    setPending(true);
    try {
      await run(`${base}/buttons`, buildRowsForm(rows), { refresh: reload });
    } finally {
      setPending(false);
    }
  };
  const clear = () =>
    void run(`${base}/clear`, {}, {
      ask: { title: "برداشتن همهٔ دکمه‌ها", text: "همهٔ دکمه‌ها از زیر پست در کانال برداشته می‌شوند.", confirmLabel: "برداشتن", tone: "danger" },
      refresh: reload,
    });
  if (!post.can_edit_buttons) {
    return (
      <GlassSection title="دکمه‌ها" description="دکمه‌های این پست از اینجا قابل تغییر نیست؛ پست باید منتشر شده و ربات در کانال ادمین باشد.">
        <ButtonList data={data} />
      </GlassSection>
    );
  }
  return (
    <GlassSection title="دکمه‌ها" description="دکمه‌های زیر پست در کانال با ذخیره عوض می‌شوند.">
      <ButtonEditor data={data} rows={rows} onChange={setRows} />
      <div className="flex flex-wrap items-center gap-3">
        <SubmitButton type="button" pending={pending} isDisabled={rows.length === 0} onPress={() => void save()}>
          ذخیرهٔ دکمه‌ها
        </SubmitButton>
        {post.can_clear_buttons ? (
          <Button variant="danger-soft" className="!h-12 !rounded-lg" onPress={clear}>
            <Icon name="solar:trash-bin-trash-linear" size={20} />
            برداشتن همهٔ دکمه‌ها
          </Button>
        ) : null}
      </div>
    </GlassSection>
  );
}

function headerMenu({ data, reload }: BodyProps): MenuAction[] {
  const { post } = data;
  const base = `${data.page_path}/posts/${post.id}`;
  const actions: MenuAction[] = [];
  const link = safeWebUrl(post.link);
  if (link) actions.push({ id: "open", label: "باز کردن در تلگرام", icon: "solar:link-round-linear", onAction: () => void window.open(link, "_blank", "noopener,noreferrer") });
  if (post.can_cancel) {
    actions.push({
      id: "cancel",
      label: "لغو انتشار",
      icon: "solar:close-circle-linear",
      danger: true,
      onAction: () =>
        void run(`${base}/cancel`, {}, {
          ask: { title: "لغو انتشار", text: "این پست در زمان تعیین‌شده منتشر نمی‌شود.", confirmLabel: "لغو انتشار", tone: "danger" },
          refresh: reload,
        }),
    });
  } else if (post.status !== "sending") {
    actions.push({
      id: "forget",
      label: "حذف از تاریخچه",
      icon: "solar:trash-bin-trash-linear",
      danger: true,
      onAction: () =>
        void run(`${base}/forget`, {}, {
          ask: { title: "حذف از تاریخچه", text: "فقط ردیف تاریخچه و آمار این پست پاک می‌شود؛ پست در کانال همان‌طور می‌ماند.", confirmLabel: "حذف", tone: "danger" },
        }).then(leaveWith),
    });
  }
  return actions;
}

function Body({ data, reload }: BodyProps) {
  return (
    <div className="flex flex-col gap-6">
      <PostSection post={data.post} />
      <StatsSection post={data.post} />
      <ButtonsSection key={JSON.stringify(data.post.buttons) + String(data.post.can_edit_buttons)} data={data} reload={reload} />
    </div>
  );
}

export function PostDetailPage() {
  const route = useChannelRoute();
  const id = route?.postId ?? null;
  const resource = useJson<PostDetailData>(route && id ? postDataPath(route.base, id) : null);
  useChannelFlash();
  const data = resource.data;
  const menu = data ? headerMenu({ data, reload: resource.reload }) : [];
  return (
    <PanelShell title="پست کانال">
      <PageHeader
        icon="solar:plain-2-bold"
        tone="blue"
        title={id ? `پست شمارهٔ ${fa(id)}` : "پست کانال"}
        description="متن، آمار و دکمه‌های این پست"
        actions={
          <>
            {menu.length ? <RowMenu label="گزینه‌های بیشتر پست" actions={menu} /> : null}
            <Button variant="outline" className="!h-12 !rounded-lg" onPress={() => window.location.assign(route?.base ?? "/")}>
              <Icon name="solar:arrow-right-linear" size={20} />
              بازگشت
            </Button>
          </>
        }
      />
      {!route ? (
        <LoadingBlock rows={4} />
      ) : id === null ? (
        <ErrorBlock message="نشانی این صفحه پست معتبری را نشان نمی‌دهد." />
      ) : (
        <Loadable state={resource} rows={5}>
          {(loaded) => <Body data={loaded} reload={resource.reload} />}
        </Loadable>
      )}
    </PanelShell>
  );
}
