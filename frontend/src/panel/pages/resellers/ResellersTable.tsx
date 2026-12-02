"use client";

import { Checkbox, Chip, Table, type Selection } from "@heroui/react";

import { fa, faId } from "../../core/format";
import { holdMenuEntry } from "../accountHold/accountHold";
import { AccountHoldChip } from "../accountHold/AccountHoldChip";
import { Ltr, RowMenu, StatusChip, type MenuAction } from "../../ui/Data";
import { UserNameLink } from "../../ui/UserNameLink";
import { roleLabel, SETUP_LABELS, STATUS_LABELS } from "./labels";
import { RiskTagChip } from "../users/RiskTagChip";
import type { ResellerRow } from "./types";
import { CheckboxMark } from "@/components/ui/Glyphs";

export type RowHandlers = {
  onEdit: (row: ResellerRow) => void;
  onTag: (row: ResellerRow) => void;
  onDeleteShop: (row: ResellerRow) => void;
  onDeleteUser: (row: ResellerRow) => void;
  onHold: (row: ResellerRow, op: "disable" | "enable") => void;
};

/** What the row's menu offers the owner. */
export function rowActions(row: ResellerRow, h: RowHandlers): MenuAction[] {
  const holds = (row.account_hold_ops ?? []).map((op): MenuAction => ({ ...holdMenuEntry(op), onAction: () => h.onHold(row, op) }));
  return [
    { id: "edit", label: "ویرایش", icon: "solar:pen-linear", onAction: () => h.onEdit(row) },
    { id: "tag", label: "تگ ریسک", icon: "solar:tag-linear", onAction: () => h.onTag(row) },
    ...holds,
    { id: "delete_shop", label: "حذف نمایندگی", icon: "solar:trash-bin-minimalistic-linear", danger: true, onAction: () => h.onDeleteShop(row) },
    { id: "delete_user", label: "حذف کاربر", icon: "solar:user-cross-linear", danger: true, onAction: () => h.onDeleteUser(row) },
  ];
}

function NameCell({ row }: { row: ResellerRow }) {
  const name = row.name || "—";
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <UserNameLink userId={row.user_id} name={name} page="resellers" />
        <span className="text-xs text-muted md:hidden">
          (<Ltr>{faId(row.telegram_id)}</Ltr>)
        </span>
      </span>
      <span className="flex flex-wrap items-center gap-1.5">
        <RiskTagChip tag={row.tag} />
        {row.bot_username ? (
          <span className="text-xs text-muted md:hidden">
            <Ltr>@{row.bot_username}</Ltr>
          </span>
        ) : null}
      </span>
    </div>
  );
}

function Check({ label }: { label: string }) {
  return (
    <Checkbox aria-label={label} slot="selection" variant="secondary">
      <Checkbox.Content>
        <Checkbox.Control>
          <CheckboxMark />
        </Checkbox.Control>
      </Checkbox.Content>
    </Checkbox>
  );
}

export function ResellersTable({
  rows,
  selected,
  onSelect,
  handlers,
}: {
  rows: ResellerRow[];
  selected: Selection;
  onSelect: (keys: Selection) => void;
  handlers: RowHandlers;
}) {
  return (
    <Table>
      <Table.ScrollContainer>
        <Table.Content aria-label="نمایندگان" className="min-w-[640px]" selectionMode="multiple" selectedKeys={selected} onSelectionChange={onSelect}>
          <Table.Header>
            <Table.Column className="w-10 pe-0">
              <Check label="انتخاب همهٔ نمایندگان" />
            </Table.Column>
            <Table.Column isRowHeader>کاربر</Table.Column>
            <Table.Column className="hidden md:table-cell">تلگرام</Table.Column>
            <Table.Column className="hidden md:table-cell">نقش</Table.Column>
            <Table.Column>وضعیت</Table.Column>
            <Table.Column className="hidden xl:table-cell">وب</Table.Column>
            <Table.Column className="hidden xl:table-cell">ربات</Table.Column>
            <Table.Column className="hidden xl:table-cell">راه‌اندازی</Table.Column>
            <Table.Column className="w-12">
              <span className="sr-only">عملیات</span>
            </Table.Column>
          </Table.Header>
          <Table.Body>
            {rows.map((row) => {
              const status = STATUS_LABELS[row.status];
              const setup = SETUP_LABELS[row.setup];
              return (
                <Table.Row key={row.user_id} id={row.user_id}>
                  <Table.Cell className="pe-0">
                    <Check label={`انتخاب ${row.name || fa(row.user_id)}`} />
                  </Table.Cell>
                  <Table.Cell>
                    <NameCell row={row} />
                  </Table.Cell>
                  <Table.Cell className="hidden md:table-cell">
                    <Ltr>{faId(row.telegram_id)}</Ltr>
                  </Table.Cell>
                  <Table.Cell className="hidden md:table-cell">
                    <Chip size="sm" variant="soft" color={row.role === "admin" ? "accent" : row.role === "reseller" ? "success" : "default"}>
                      <Chip.Label>{roleLabel(row.role)}</Chip.Label>
                    </Chip>
                  </Table.Cell>
                  <Table.Cell>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <StatusChip color={status.color}>{status.label}</StatusChip>
                      <AccountHoldChip hold={row.account_hold} />
                    </div>
                  </Table.Cell>
                  <Table.Cell className="hidden xl:table-cell">{row.web_username ? <Ltr>{row.web_username}</Ltr> : "—"}</Table.Cell>
                  <Table.Cell className="hidden xl:table-cell">{row.bot_username ? <Ltr>@{row.bot_username}</Ltr> : "—"}</Table.Cell>
                  <Table.Cell className="hidden xl:table-cell">{setup ? <StatusChip color={setup.color}>{setup.label}</StatusChip> : "—"}</Table.Cell>
                  <Table.Cell>
                    <RowMenu label={`عملیات ${row.name || fa(row.user_id)}`} actions={rowActions(row, handlers)} />
                  </Table.Cell>
                </Table.Row>
              );
            })}
          </Table.Body>
        </Table.Content>
      </Table.ScrollContainer>
    </Table>
  );
}
