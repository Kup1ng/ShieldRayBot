"use client";

/** Sent and queued group messages: progress follows a running send, a row stops or deletes, the owner deletes in bulk. */

import { Button, type Selection } from "@heroui/react";
import { useEffect, useMemo, useState } from "react";

import { Icon } from "@/icons/Icon";

import { run } from "../../../core/actions";
import { fa, formatDateTime } from "../../../core/format";
import { BulkBar, Ltr, StatusChip } from "../../../ui/Data";
import { GlassSection } from "../../../ui/Page";
import { RowActions, SelectableTable, selectedIds, type Column, type RowAction } from "../../catalog/Tables";
import type { BroadcastRow } from "../types";
import { GroupMessageDetail } from "./GroupMessageDetail";

/** An active send moves on its own; the table follows it without a manual reload. */
export const POLL_MS = 5000;
const BULK_DELETE_PATH = "/broadcast/history/bulk-action";
const OWNER_PAGE = "/broadcast";

const COLUMNS: Column[] = [
  { id: "id", label: "#", rowHeader: true },
  { id: "time", label: "زمان" },
  { id: "audience", label: "مخاطب", className: "hidden sm:table-cell" },
  { id: "text", label: "متن" },
  { id: "result", label: "نتیجه" },
  { id: "by", label: "توسط", className: "hidden md:table-cell" },
  { id: "status", label: "وضعیت" },
  { id: "actions", label: <span className="sr-only">عملیات</span> },
];

function RowStatus({ row }: { row: BroadcastRow }) {
  if (row.is_active) return <StatusChip color="warning">{row.status_label}</StatusChip>;
  if (row.status === "failed") return <StatusChip color="danger">{row.status_label}</StatusChip>;
  if (row.status === "cancelled") return <StatusChip color="default">{row.status_label}</StatusChip>;
  if (row.fail_count) return <StatusChip color="danger">{fa(row.fail_count)} ناموفق</StatusChip>;
  return <StatusChip color="success">موفق</StatusChip>;
}

function ResultCell({ row }: { row: BroadcastRow }) {
  return (
    <div className="flex flex-col gap-0.5">
      <Ltr>
        {fa(row.ok_count)}/{fa(row.total)}
      </Ltr>
      <span className="text-xs text-muted">
        {row.fail_count ? `ناموفق ${fa(row.fail_count)}` : null}
        {row.fail_count && row.review_count ? " · " : null}
        {row.review_count ? `نامشخص ${fa(row.review_count)}` : null}
      </span>
    </div>
  );
}

function TimeCell({ row }: { row: BroadcastRow }) {
  return (
    <div className="flex flex-col gap-0.5 text-muted">
      <Ltr>{formatDateTime(row.created_at)}</Ltr>
      {row.scheduled_for ? <span className="text-xs">زمان‌بندی: {row.scheduled_for}</span> : null}
    </div>
  );
}

function TextCell({ row }: { row: BroadcastRow }) {
  return (
    <div className="flex max-w-[260px] flex-col items-start gap-1 whitespace-normal">
      <span dir="auto" className="line-clamp-2 break-words">
        {row.text_snippet}
        {row.text_truncated ? "…" : ""}
      </span>
      {row.has_buttons || row.media_label ? (
        <div className="flex flex-wrap gap-1">
          {row.has_buttons ? <StatusChip color="default">با دکمه</StatusChip> : null}
          {row.has_buttons && row.share_buttons ? <StatusChip color="default">قابل فوروارد</StatusChip> : null}
          {row.media_label ? <StatusChip color="default">{row.media_label}</StatusChip> : null}
        </div>
      ) : null}
    </div>
  );
}

function detailAction(row: BroadcastRow, open: (id: number) => void): RowAction {
  return { id: "detail", label: "جزئیات", icon: "solar:document-text-linear", run: () => open(row.id) };
}

/** A running send is stopped first; a finished one is deleted. Both ask what will happen. */
function rowAction(row: BroadcastRow, pagePath: string, refresh: () => void): RowAction {
  if (row.is_active) {
    return {
      id: "cancel",
      label: "توقف",
      icon: "solar:stop-circle-bold",
      tone: "danger",
      confirmText: { message: "توقف ارسال", description: "ارسال متوقف شود؟ پیام‌های فرستاده‌شده برنمی‌گردند.", confirmLabel: "توقف" },
      run: () => void run(`${pagePath}/history/${row.id}/cancel`, {}, { success: "ارسال متوقف شد.", refresh }),
    };
  }
  return {
    id: "delete",
    label: "حذف",
    icon: "solar:trash-bin-trash-bold",
    tone: "danger",
    confirmText: { message: "تأیید حذف", description: "این رکورد حذف شود؟", confirmLabel: "حذف" },
    run: () => void run(`${pagePath}/history/${row.id}/delete`, {}, { success: "رکورد حذف شد.", refresh }),
  };
}

type HistoryProps = {
  rows: BroadcastRow[];
  pagePath: string;
  /** Only the owner selects rows to delete together. */
  selectable: boolean;
  reload: () => void;
};

export function GroupMessageHistory({ rows, pagePath, selectable, reload }: HistoryProps) {
  const [keys, setKeys] = useState<Selection>(new Set());
  const [detailId, setDetailId] = useState<number | null>(null);
  const anyActive = rows.some((row) => row.is_active);
  useEffect(() => {
    if (!anyActive) return;
    const timer = window.setInterval(reload, POLL_MS);
    return () => window.clearInterval(timer);
  }, [anyActive, reload]);

  // A running or queued send is stopped first; the server refuses to delete it.
  const deletable = useMemo(() => rows.filter((row) => !row.is_active).map((row) => row.id), [rows]);
  const selected = useMemo(() => selectedIds(keys, deletable), [keys, deletable]);

  const clearAll = () =>
    void run(`${pagePath}/history/clear`, {}, {
      ask: { title: "پاک کردن تاریخچه", text: "همه تاریخچه پیام‌های گروهی پاک شود؟", confirmLabel: "پاک کردن", tone: "danger" },
      success: "تاریخچه پاک شد.",
      refresh: reload,
    });

  const bulkDelete = () =>
    void run(BULK_DELETE_PATH, { action: "delete", ids: selected.map(String), return_to: OWNER_PAGE }, {
      ask: { title: "حذف گروهی", text: `${fa(selected.length)} رکورد تاریخچه حذف شوند؟`, confirmLabel: "حذف", tone: "danger" },
      success: "رکوردها حذف شدند.",
      refresh: () => {
        setKeys(new Set());
        reload();
      },
    });

  return (
    <GlassSection
      title="تاریخچه ارسال"
      description={rows.length ? `${fa(rows.length)} پیام` : undefined}
      actions={
        rows.length ? (
          <Button size="sm" variant="ghost" className="bg-danger/10 text-danger" onPress={clearAll}>
            <Icon name="solar:trash-bin-trash-linear" size={18} />
            پاک کردن تاریخچه
          </Button>
        ) : null
      }
    >
      <SelectableTable
        ariaLabel="تاریخچه ارسال"
        columns={COLUMNS}
        rows={rows}
        rowId={(row) => row.id}
        empty="هنوز پیامی ارسال نشده"
        minWidth={720}
        selected={selectable ? keys : undefined}
        onSelectedChange={selectable ? setKeys : undefined}
        unselectable={(row) => row.is_active}
        cells={(row) => [
          <Ltr key="i">{fa(row.id)}</Ltr>,
          <TimeCell key="t" row={row} />,
          <span key="a">{row.audience_label}</span>,
          <TextCell key="x" row={row} />,
          <ResultCell key="r" row={row} />,
          <span key="b" className="text-muted">{row.created_by || "—"}</span>,
          <RowStatus key="s" row={row} />,
          <RowActions key="o" label={`عملیات پیام ${fa(row.id)}`} actions={[detailAction(row, setDetailId), rowAction(row, pagePath, reload)]} />,
        ]}
      />
      {selectable ? (
        <BulkBar
          selected={selected.length}
          label="عملیات گروهی تاریخچه"
          onClear={() => setKeys(new Set())}
          buttons={[{ op: "delete", label: "حذف", count: selected.length, danger: true, onPress: bulkDelete }]}
        />
      ) : null}
      <GroupMessageDetail pagePath={pagePath} id={detailId} onClose={() => setDetailId(null)} reload={reload} />
    </GlassSection>
  );
}
