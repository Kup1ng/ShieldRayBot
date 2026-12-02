"use client";

/** The connected channels: status, button mode and automatic buttons, with the «⋯» menu of each. */

import { fa, formatDateTime } from "../../../core/format";
import { run } from "../../../core/actions";
import { Ltr, StatusChip } from "../../../ui/Data";
import { RowActions, SelectableTable, type Column, type RowAction } from "../../catalog/Tables";
import { AUTO_ANCHOR, CHANNEL_CHIP, channelPage, safeWebUrl } from "./channels";
import type { ChannelRow, ModeOption } from "./types";

const COLUMNS: Column[] = [
  { id: "channel", label: "کانال", rowHeader: true },
  { id: "status", label: "وضعیت" },
  { id: "mode", label: "حالت دکمه", className: "hidden sm:table-cell" },
  { id: "auto", label: "دکمهٔ خودکار", className: "hidden md:table-cell" },
  { id: "checked", label: "آخرین بررسی", className: "hidden lg:table-cell" },
  { id: "actions", label: <span className="sr-only">عملیات</span> },
];

function ChannelCell({ row }: { row: ChannelRow }) {
  const link = safeWebUrl(row.url);
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <span className="max-w-56 truncate font-medium" dir="auto" title={row.title}>
        {row.title || "—"}
      </span>
      {row.username ? (
        <span className="text-xs text-muted">
          {link ? (
            <a href={link} target="_blank" rel="noopener noreferrer" className="hover:underline">
              <Ltr>@{row.username}</Ltr>
            </a>
          ) : (
            <Ltr>@{row.username}</Ltr>
          )}
        </span>
      ) : (
        <span className="text-xs text-muted">کانال خصوصی</span>
      )}
    </div>
  );
}

function StatusCell({ row }: { row: ChannelRow }) {
  return (
    <div className="flex flex-col items-start gap-1 whitespace-normal">
      <StatusChip color={CHANNEL_CHIP[row.status] ?? "default"}>{row.status_label}</StatusChip>
      {row.status === "active" && !row.can_post ? <span className="text-xs text-danger">ربات اجازهٔ انتشار ندارد</span> : null}
    </div>
  );
}

type ActionContext = { pagePath: string; modes: readonly ModeOption[]; reload: () => void };

/** The «⋯» menu of a channel: details, a fresh rights check, the other button mode, the automatic buttons, removal. */
export function channelActions(row: ChannelRow, { pagePath, modes, reload }: ActionContext): RowAction[] {
  const base = `${pagePath}/${row.id}`;
  const actions: RowAction[] = [
    { id: "detail", label: "جزئیات", icon: "solar:settings-linear", run: () => window.location.assign(channelPage(pagePath, row.id)) },
    {
      id: "recheck",
      label: row.status === "pending" ? "تأیید و بررسی دسترسی" : "بررسی دوباره دسترسی",
      icon: "solar:refresh-linear",
      run: () => void run(`${base}/recheck`, {}, { refresh: reload }),
    },
  ];
  const other = modes.find((mode) => mode.value !== row.button_mode);
  if (other) {
    actions.push({
      id: "mode",
      label: `حالت دکمه: ${other.label}`,
      icon: "solar:tuning-2-linear",
      run: () => void run(`${base}/mode`, { button_mode: other.value }, { refresh: reload }),
    });
  }
  actions.push({ id: "auto", label: "دکمهٔ خودکار", icon: "solar:link-round-linear", run: () => window.location.assign(`${channelPage(pagePath, row.id)}#${AUTO_ANCHOR}`) });
  actions.push({
    id: "remove",
    label: "حذف کانال",
    icon: "solar:trash-bin-trash-linear",
    tone: "danger",
    confirmText: {
      message: "حذف کانال",
      description: "کانال از ShieldRay حذف می‌شود و ربات از آن خارج می‌شود. پست‌های کانال همان‌طور می‌مانند.",
      confirmLabel: "حذف کانال",
    },
    run: () => void run(`${base}/remove`, {}, { refresh: reload }),
  });
  return actions;
}

type TableProps = { rows: ChannelRow[]; modes: readonly ModeOption[]; pagePath: string; reload: () => void; empty: string };

export function ChannelTable({ rows, modes, pagePath, reload, empty }: TableProps) {
  return (
    <SelectableTable
      ariaLabel="کانال‌های متصل"
      columns={COLUMNS}
      rows={rows}
      rowId={(row) => row.id}
      empty={empty}
      minWidth={640}
      cells={(row) => [
        <ChannelCell key="c" row={row} />,
        <StatusCell key="s" row={row} />,
        <span key="m">{row.button_mode_label}</span>,
        <span key="a">{row.auto_enabled ? `روشن (${fa(row.auto_count)} دکمه)` : "خاموش"}</span>,
        <Ltr key="t" className="text-muted">{formatDateTime(row.checked_at)}</Ltr>,
        <RowActions key="o" label={`عملیات کانال ${row.title || fa(row.id)}`} actions={channelActions(row, { pagePath, modes, reload })} />,
      ]}
    />
  );
}
