"use client";

/** Recent posts with what each brought: status, visitors, new people, buyers, orders and button taps. */

import { useEffect } from "react";

import { run } from "../../../core/actions";
import { fa, formatDateTime } from "../../../core/format";
import { Ltr, StatusChip } from "../../../ui/Data";
import { GlassSection } from "../../../ui/Page";
import { RowActions, SelectableTable, type Column, type RowAction } from "../../catalog/Tables";
import { POST_CHIP, postPage, safeWebUrl } from "./channels";
import type { PostRow, PostStats } from "./types";

/** A post being sent moves on its own; the table follows it without a manual reload. */
export const POLL_MS = 5000;

const COLUMNS: Column[] = [
  { id: "id", label: "#", className: "hidden md:table-cell" },
  { id: "post", label: "پست", rowHeader: true },
  { id: "channel", label: "کانال", className: "hidden sm:table-cell" },
  { id: "status", label: "وضعیت" },
  { id: "stats", label: "آمار", className: "hidden lg:table-cell" },
  { id: "time", label: "زمان", className: "hidden md:table-cell" },
  { id: "actions", label: <span className="sr-only">عملیات</span> },
];

const STAT_LABELS: [keyof PostStats, string][] = [
  ["visitors", "بازدید"],
  ["new_people", "جدید"],
  ["buyers", "خریدار"],
  ["orders", "سفارش"],
  ["taps", "لمس"],
];

/** The figures of one post, one «label number» pair each. */
export function StatsLine({ stats }: { stats: PostStats }) {
  return (
    <dl className="flex flex-wrap gap-x-3 gap-y-1 text-xs">
      {STAT_LABELS.map(([key, label]) => (
        <div key={key} className="flex gap-1">
          <dt className="text-muted">{label}</dt>
          <dd className="num font-medium">{fa(stats[key])}</dd>
        </div>
      ))}
    </dl>
  );
}

function PostCell({ row }: { row: PostRow }) {
  return (
    <div className="flex max-w-[280px] flex-col items-start gap-1 whitespace-normal">
      <span dir="auto" className="line-clamp-2 break-words">
        {row.text_snippet || "—"}
        {row.text_truncated ? "…" : ""}
      </span>
      <div className="flex flex-wrap gap-1">
        <StatusChip color="default">{row.kind_label}</StatusChip>
        {row.media_label ? <StatusChip color="default">{row.media_label}</StatusChip> : null}
        {row.button_count ? <StatusChip color="default">{`${fa(row.button_count)} دکمه`}</StatusChip> : null}
        {row.forwarded ? <StatusChip color="default">فوروارد</StatusChip> : null}
      </div>
      <div className="lg:hidden">
        <StatsLine stats={row.stats} />
      </div>
    </div>
  );
}

function StatusCell({ row }: { row: PostRow }) {
  return (
    <div className="flex max-w-[260px] flex-col items-start gap-1 whitespace-normal">
      <StatusChip color={POST_CHIP[row.status] ?? "default"}>{row.status_label}</StatusChip>
      {row.scheduled_for ? <span className="text-xs text-muted">{row.scheduled_for}</span> : null}
      {row.error_message ? <span className="text-xs text-danger">{row.error_message}</span> : null}
    </div>
  );
}

type ActionContext = { pagePath: string; reload: () => void };

/** What a row's «⋯» menu offers; a queued post is cancelled, a finished one is forgotten (both ask first). */
export function postActions(row: PostRow, { pagePath, reload }: ActionContext): RowAction[] {
  const actions: RowAction[] = [
    { id: "detail", label: "جزئیات", icon: "solar:document-text-linear", run: () => window.location.assign(postPage(pagePath, row.id)) },
  ];
  const link = safeWebUrl(row.link);
  if (link) actions.push({ id: "open", label: "باز کردن در تلگرام", icon: "solar:link-round-linear", run: () => void window.open(link, "_blank", "noopener,noreferrer") });
  if (row.status === "scheduled") {
    actions.push({
      id: "cancel",
      label: "لغو انتشار",
      icon: "solar:close-circle-linear",
      tone: "danger",
      confirmText: { message: "لغو انتشار", description: "این پست در زمان تعیین‌شده منتشر نمی‌شود.", confirmLabel: "لغو انتشار" },
      run: () => void run(`${pagePath}/posts/${row.id}/cancel`, {}, { refresh: reload }),
    });
  } else if (row.status !== "sending") {
    actions.push({
      id: "forget",
      label: "حذف از تاریخچه",
      icon: "solar:trash-bin-trash-linear",
      tone: "danger",
      confirmText: { message: "حذف از تاریخچه", description: "فقط ردیف تاریخچه و آمار آن پاک می‌شود؛ پست در کانال همان‌طور می‌ماند.", confirmLabel: "حذف" },
      run: () => void run(`${pagePath}/posts/${row.id}/forget`, {}, { refresh: reload }),
    });
  }
  return actions;
}

type HistoryProps = { rows: PostRow[]; pagePath: string; reload: () => void; showChannel?: boolean; title?: string };

export function PostHistory({ rows, pagePath, reload, showChannel = true, title = "پست‌های اخیر" }: HistoryProps) {
  const sending = rows.some((row) => row.status === "sending");
  useEffect(() => {
    if (!sending) return;
    const timer = window.setInterval(reload, POLL_MS);
    return () => window.clearInterval(timer);
  }, [sending, reload]);
  const columns = showChannel ? COLUMNS : COLUMNS.filter((column) => column.id !== "channel");
  return (
    <GlassSection title={title} description={rows.length ? `${fa(rows.length)} پست` : undefined}>
      <SelectableTable
        ariaLabel={title}
        columns={columns}
        rows={rows}
        rowId={(row) => row.id}
        empty="هنوز پستی منتشر نشده"
        minWidth={720}
        cells={(row) =>
          [
            <Ltr key="i">{fa(row.id)}</Ltr>,
            <PostCell key="p" row={row} />,
            showChannel ? <span key="c" dir="auto">{row.channel_title || "—"}</span> : null,
            <StatusCell key="s" row={row} />,
            <StatsLine key="n" stats={row.stats} />,
            <Ltr key="t" className="text-muted">{formatDateTime(row.sent_at ?? row.created_at)}</Ltr>,
            <RowActions key="o" label={`عملیات پست ${fa(row.id)}`} actions={postActions(row, { pagePath, reload })} />,
          ].filter((cell) => cell !== null)
        }
      />
    </GlassSection>
  );
}
