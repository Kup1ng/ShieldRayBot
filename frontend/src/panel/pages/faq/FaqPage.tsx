"use client";

/** «سوالات متداول»: the questions of the customer area in order, with counters, and the dialog that adds or edits one. */

import { Button } from "@heroui/react";
import { useState } from "react";

import { Icon } from "@/icons/Icon";

import { run } from "../../core/actions";
import { useJson, useUrlFlash } from "../../core/data";
import { fa } from "../../core/format";
import { PanelShell } from "../../layout/PanelShell";
import { RowMenu, StatusChip, type MenuAction } from "../../ui/Data";
import { GlassSection, PageHeader } from "../../ui/Page";
import { EmptyBlock, Loadable, Notice } from "../../ui/States";
import { FaqDialog } from "./FaqDialog";
import type { FaqData, FaqItem } from "./types";

type Editing = { item: FaqItem | null };

function itemMenu(item: FaqItem, index: number, last: boolean, edit: () => void, post: (action: string, ask?: boolean) => void): MenuAction[] {
  const actions: MenuAction[] = [{ id: "edit", label: "ویرایش", icon: "solar:pen-linear", onAction: edit }];
  if (index > 0) actions.push({ id: "up", label: "بالا", icon: "solar:arrow-up-linear", onAction: () => post("up") });
  if (!last) actions.push({ id: "down", label: "پایین", icon: "solar:arrow-down-linear", onAction: () => post("down") });
  actions.push(
    item.is_active
      ? { id: "hide", label: "پنهان", icon: "solar:eye-closed-linear", onAction: () => post("hide") }
      : { id: "show", label: "نمایش", icon: "solar:eye-linear", onAction: () => post("show") },
    { id: "delete", label: "حذف", icon: "solar:trash-bin-trash-linear", danger: true, onAction: () => post("delete", true) },
  );
  return actions;
}

function FaqRow({ item, index, last, edit, reload }: { item: FaqItem; index: number; last: boolean; edit: () => void; reload: () => void }) {
  const post = (action: string, ask = false) =>
    void run(`/faq/${item.id}/${action}`, {}, { refresh: reload, ...(ask ? { ask: { title: "این سوال حذف شود؟", text: "سوال و دکمه‌هایش برای همیشه حذف می‌شود.", confirmLabel: "حذف سوال", tone: "danger" as const } } : {}) });
  return (
    <li className="inset-tile flex items-center justify-between gap-3 rounded-lg p-3">
      <div className="flex min-w-0 flex-col gap-1">
        <span className="truncate text-sm font-semibold text-foreground">{item.question}</span>
        <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
          <span>بازدید: <bdi className="num">{fa(item.view_count)}</bdi></span>
          <span>تیکت: <bdi className="num">{fa(item.ticket_count)}</bdi></span>
        </span>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <StatusChip color={item.is_active ? "success" : "default"}>{item.is_active ? "فعال" : "پنهان"}</StatusChip>
        <RowMenu label={`عملیات ${item.question}`} actions={itemMenu(item, index, last, edit, post)} />
      </div>
    </li>
  );
}

function ImportNotice({ reload }: { reload: () => void }) {
  const convert = () => void run("/faq/import", {}, { refresh: reload, ask: { title: "متن قدیمی به سوال تبدیل شود؟", text: "متن تک‌بخشی سوالات متداول به چند سوال جدا تبدیل می‌شود.", confirmLabel: "تبدیل" } });
  return (
    <Notice tone="accent" title="متن قدیمی سوالات متداول" action={<Button size="sm" variant="outline" onPress={convert}>تبدیل به سوال</Button>}>
      یک متن تک‌بخشی از قبل ذخیره شده است؛ آن را به سوال‌های جدا تبدیل کنید.
    </Notice>
  );
}

function FaqBody({ data, reload, editing, setEditing }: { data: FaqData; reload: () => void; editing: Editing | null; setEditing: (value: Editing | null) => void }) {
  return (
    <div className="flex flex-col gap-6">
      {data.has_legacy ? <ImportNotice reload={reload} /> : null}
      <GlassSection title="سوال‌ها" description={`${fa(data.items.length)} از ${fa(data.max_items)} سوال`}>
        {data.items.length ? (
          <ul aria-label="سوالات متداول" className="flex flex-col gap-2">
            {data.items.map((item, index) => (
              <FaqRow key={item.id} item={item} index={index} last={index === data.items.length - 1} edit={() => setEditing({ item })} reload={reload} />
            ))}
          </ul>
        ) : (
          <EmptyBlock icon="solar:question-circle-linear" title="هنوز سوالی اضافه نشده" description="با «افزودن سوال» اولین سوال را بنویسید." />
        )}
      </GlassSection>
      {editing ? <FaqDialog key={editing.item?.id ?? "new"} data={data} item={editing.item} onClose={() => setEditing(null)} onSaved={reload} /> : null}
    </div>
  );
}

export function FaqPage() {
  const list = useJson<FaqData>("/api/panel/faq");
  useUrlFlash();
  const [editing, setEditing] = useState<Editing | null>(null);
  const data = list.data;
  const full = data ? !data.can_add : false;
  const add = data ? (
    <div className="flex flex-col items-end gap-1">
      <Button className="button--ink !h-12 !rounded-lg" isDisabled={full} onPress={() => setEditing({ item: null })}>
        <Icon name="solar:add-circle-linear" size={18} />
        افزودن سوال
      </Button>
      {full ? <span className="text-xs text-muted">به سقف <bdi className="num">{fa(data.max_items)}</bdi> سوال رسیده‌اید.</span> : null}
    </div>
  ) : null;
  return (
    <PanelShell title="سوالات متداول">
      <PageHeader icon="solar:question-circle-linear" tone="blue" title="سوالات متداول" description="سوال‌هایی که مشتری در ربات می‌بیند، به ترتیب نمایش" actions={add} />
      <Loadable state={list} rows={4}>
        {(loaded) => <FaqBody data={loaded} reload={list.reload} editing={editing} setEditing={setEditing} />}
      </Loadable>
    </PanelShell>
  );
}
