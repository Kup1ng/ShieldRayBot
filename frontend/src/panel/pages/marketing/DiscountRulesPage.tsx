"use client";

import { Button } from "@heroui/react";
import { useState } from "react";

import { Icon } from "@/icons/Icon";

import { run } from "../../core/actions";
import { fa } from "../../core/format";
import { useJson, useUrlFlash } from "../../core/data";
import { PanelShell } from "../../layout/PanelShell";
import { StatusChip } from "../../ui/Data";
import { FormModal } from "../../ui/Fields";
import { GlassSection, PageHeader } from "../../ui/Page";
import { Loadable } from "../../ui/States";
import { RowActions, SelectableTable, type Column, type RowAction } from "../catalog/Tables";
import { CouponPrograms } from "./CouponPrograms";
import { DiscountBudget } from "./DiscountBudget";
import { DiscountRuleForm, RULES_PATH } from "./DiscountRuleForm";
import { audienceDetail, reductionLabel, resultsLabel, ruleStatus, ruleSummary, usesLabel } from "./discountRuleFields";
import type { DiscountRuleRow, DiscountRulesData } from "./discountRulesTypes";
import { MarketingStrip } from "./sections";

function columns(reportDays: number): Column[] {
  return [
    { id: "name", label: "قانون", rowHeader: true },
    { id: "audience", label: "مشتری" },
    { id: "reduction", label: "تخفیف" },
    { id: "uses", label: "استفاده" },
    { id: "results", label: `نتیجهٔ ${fa(reportDays)} روز اخیر` },
    { id: "status", label: "وضعیت" },
    { id: "actions", label: <span className="sr-only">عملیات</span> },
  ];
}

function rowActions(rule: DiscountRuleRow, onEdit: () => void, reload: () => void): RowAction[] {
  const base = `${RULES_PATH}/${rule.id}`;
  return [
    { id: "edit", label: "ویرایش", icon: "solar:pen-bold", run: onEdit },
    {
      id: "toggle",
      label: rule.enabled ? "غیرفعال کردن" : "فعال کردن",
      icon: "solar:power-bold",
      run: () => void run(`${base}/toggle`, { enabled: !rule.enabled }, { success: rule.enabled ? "قانون غیرفعال شد." : "قانون فعال شد.", refresh: reload }),
    },
    {
      id: "delete",
      label: "حذف",
      icon: "solar:trash-bin-trash-bold",
      tone: "danger",
      run: () =>
        void run(
          `${base}/delete`,
          {},
          {
            ask: { title: `حذف قانون «${rule.name}»؟`, text: "قانون برای خریدهای تازه اعمال نمی‌شود. سفارش‌های قبلی همان قیمت قبلی را نگه می‌دارند.", confirmLabel: "حذف", tone: "danger" },
            success: "قانون حذف شد.",
            refresh: reload,
          },
        ),
    },
  ];
}

function ruleCells(rule: DiscountRuleRow, data: DiscountRulesData, actions: RowAction[]) {
  const status = ruleStatus(rule);
  const audience = data.audiences.find((item) => item.id === rule.audience)?.label ?? rule.audience;
  const detail = audienceDetail(rule);
  return [
    <span key="n" className="flex min-w-48 flex-col">
      <bdi className="truncate font-medium text-foreground" title={rule.name}>{rule.name}</bdi>
      <span className="truncate text-xs text-muted">{ruleSummary(rule, data.events, data.plans)}</span>
    </span>,
    <span key="a" className="flex flex-col">
      <span>{audience}</span>
      {detail ? <span className="text-xs text-muted">{detail}</span> : null}
    </span>,
    <bdi key="r" className="num">{reductionLabel(rule)}</bdi>,
    <span key="u" className="num">{usesLabel(rule)}</span>,
    <span key="s" className="num">{resultsLabel(rule.results)}</span>,
    <StatusChip key="st" color={status.color}>{status.label}</StatusChip>,
    <RowActions key="ac" label={`عملیات ${rule.name}`} actions={actions} />,
  ];
}

function RulesSection({ data, reload }: { data: DiscountRulesData; reload: () => void }) {
  const [editing, setEditing] = useState<DiscountRuleRow | "new" | null>(null);
  const close = () => setEditing(null);
  const saved = () => {
    close();
    reload();
  };
  const rule = editing === "new" ? null : editing;
  return (
    <>
      <GlassSection
        title="قانون‌ها"
        description={`${fa(data.rules.length)} قانون`}
        actions={
          <Button className="button--ink !h-10 !rounded-lg" onPress={() => setEditing("new")}>
            <Icon name="solar:add-circle-bold" size={18} />
            قانون تازه
          </Button>
        }
      >
        <p className="text-sm leading-6 text-muted">
          بهترین قانونِ جور با خرید اعمال می‌شود و هیچ‌وقت قیمت را پایین‌تر از بهای تمام‌شدهٔ فروشگاه نمی‌برد. کد تخفیفی که مشتری وارد می‌کند فقط وقتی جای قانون را می‌گیرد که تخفیف بیشتری بدهد.
        </p>
        <SelectableTable
          ariaLabel="قانون‌های تخفیف خودکار"
          columns={columns(data.report_days)}
          rows={data.rules}
          rowId={(row) => row.id}
          empty="هنوز قانونی تعریف نشده است."
          cells={(row) => ruleCells(row, data, rowActions(row, () => setEditing(row), reload))}
          minWidth={880}
        />
      </GlassSection>
      <FormModal isOpen={editing !== null} onOpenChange={(open) => !open && close()} title={rule ? "ویرایش قانون" : "قانون تازه"} size="md">
        {editing !== null ? <DiscountRuleForm key={rule?.id ?? "new"} rule={rule} options={data} onSaved={saved} onCancel={close} /> : null}
      </FormModal>
    </>
  );
}

function DiscountRulesBody({ data, reload }: { data: DiscountRulesData; reload: () => void }) {
  return (
    <>
      <MarketingStrip sections={data.sections} />
      <div className="flex flex-col gap-6">
        <RulesSection data={data} reload={reload} />
        <CouponPrograms data={data} reload={reload} />
        <DiscountBudget budget={data.budget} reload={reload} />
      </div>
    </>
  );
}

export function DiscountRulesPage() {
  const list = useJson<DiscountRulesData>("/api/panel/discount-rules");
  useUrlFlash();
  return (
    <PanelShell title="تخفیف خودکار">
      <PageHeader icon="solar:magic-stick-3-bold" tone="orange" title="تخفیف خودکار" description="قانون‌هایی که تخفیف را بدون کد و خودکار روی خرید مشتری اعمال می‌کنند" />
      <Loadable state={list} rows={4}>
        {(data) => <DiscountRulesBody data={data} reload={list.reload} />}
      </Loadable>
    </PanelShell>
  );
}
