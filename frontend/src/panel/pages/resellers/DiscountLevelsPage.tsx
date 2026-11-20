"use client";

import { Button, toast } from "@heroui/react";
import { useState } from "react";

import { Icon } from "@/icons/Icon";

import { confirm } from "../../core/confirm";
import { useJson, useUrlFlash } from "../../core/data";
import { fa, toman } from "../../core/format";
import { PanelShell } from "../../layout/PanelShell";
import { Ltr, RowMenu } from "../../ui/Data";
import { GlassSection, PageHeader } from "../../ui/Page";
import { SectionTabs } from "../../ui/SectionTabs";
import { EmptyBlock, Loadable } from "../../ui/States";
import { RESELLER_TABS } from "./labels";
import { LevelDialog } from "./LevelDialog";
import { sendJson, toastFailure } from "./termsApi";
import type { DiscountLevel, LevelsAnswer } from "./termsTypes";

const LEVELS_PATH = "/api/panel/reseller-levels";

/** What the confirmation says before a level goes: shops that reached it fall back to the level below. */
export function deleteLevelAsk(level: DiscountLevel): { title: string; description: string } {
  return {
    title: `حذف سطح «${level.title}»؟`,
    description: `از این لحظه نماینده‌هایی که در حالت «بر اساس سطح ماهانه» به این سطح می‌رسیدند، تخفیف سطح پایین‌تر (یا بدون تخفیف) را می‌گیرند. فروش‌های قبلی تغییر نمی‌کنند.`,
  };
}

function LevelRow({ level, onEdit, onDelete }: { level: DiscountLevel; onEdit: () => void; onDelete: () => void }) {
  return (
    <li className="flex items-center gap-3 border-b border-border py-3 last:border-b-0">
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <strong className="text-sm text-foreground">{level.title}</strong>
        <span className="text-xs text-muted">
          از <Ltr>{toman(level.min_monthly_amount)}</Ltr> خرید در ماه
        </span>
      </div>
      <strong className="num text-sm text-foreground">
        <Ltr>{`${fa(level.discount_percent)}٪`}</Ltr>
      </strong>
      <RowMenu
        label={`عملیات ${level.title}`}
        actions={[
          { id: "edit", label: "ویرایش", icon: "solar:pen-linear", onAction: onEdit },
          { id: "delete", label: "حذف", icon: "solar:trash-bin-trash-linear", danger: true, onAction: onDelete },
        ]}
      />
    </li>
  );
}

function LevelsList({ levels, reload, onAdd, onEdit }: { levels: DiscountLevel[]; reload: () => void; onAdd: () => void; onEdit: (level: DiscountLevel) => void }) {
  const remove = async (level: DiscountLevel) => {
    const ask = deleteLevelAsk(level);
    if (!(await confirm(ask.title, { description: ask.description, confirmLabel: "حذف سطح", tone: "danger" }))) return;
    const result = await sendJson("DELETE", `${LEVELS_PATH}/${level.id}`);
    if (result.ok) toast.success("سطح حذف شد");
    else toastFailure(result);
    reload();
  };

  return (
    <GlassSection title="سطح‌های تخفیف" description={`${fa(levels.length)} سطح؛ از کمترین خرید ماهانه به بیشترین`}>
      {levels.length ? (
        <ul aria-label="سطح‌های تخفیف" className="flex flex-col">
          {levels.map((level) => (
            <LevelRow key={level.id} level={level} onEdit={() => onEdit(level)} onDelete={() => void remove(level)} />
          ))}
        </ul>
      ) : (
        <EmptyBlock icon="solar:medal-ribbon-linear" title="هنوز سطحی نساخته‌اید" description="تا سطحی نباشد، نماینده‌های حالت «بر اساس سطح ماهانه» تخفیفی نمی‌گیرند.">
          <Button className="button--ink !h-12 !rounded-lg px-6 text-sm" onPress={onAdd}>
            <Icon name="solar:add-circle-linear" size={20} />
            افزودن سطح
          </Button>
        </EmptyBlock>
      )}
    </GlassSection>
  );
}

/** `null` is closed; `{ level: null }` adds a level; otherwise the level is edited. */
type DialogState = { level: DiscountLevel | null } | null;

function Content({ levels, reload }: { levels: DiscountLevel[]; reload: () => void }) {
  const [dialog, setDialog] = useState<DialogState>(null);
  return (
    <>
      <PageHeader
        icon="solar:medal-ribbon-bold"
        tone="orange"
        title="سطح‌های تخفیف"
        description="تخفیف خرید نماینده از مالک، بر اساس خرید همین ماه شمسی"
        actions={
          <Button className="button--ink !h-12 !rounded-lg px-6 text-sm" onPress={() => setDialog({ level: null })}>
            <Icon name="solar:add-circle-linear" size={20} />
            افزودن سطح
          </Button>
        }
      />
      <SectionTabs label="نمایندگی" items={RESELLER_TABS} active="levels" />
      <p className="mb-6 text-sm text-muted">سطح‌ها فقط برای نماینده‌هایی اعمال می‌شود که نوع تخفیفشان «بر اساس سطح ماهانه» است؛ بالاترین سطحی که خرید قطعی‌شدهٔ این ماه شمسی (به وقت تهران) به آن برسد، درصد را تعیین می‌کند.</p>
      <LevelsList levels={levels} reload={reload} onAdd={() => setDialog({ level: null })} onEdit={(level) => setDialog({ level })} />
      <LevelDialog open={dialog !== null} level={dialog?.level ?? null} onClose={() => setDialog(null)} onDone={reload} />
    </>
  );
}

export function DiscountLevelsPage() {
  useUrlFlash();
  const state = useJson<LevelsAnswer>(LEVELS_PATH);
  return (
    <PanelShell title="سطح‌های تخفیف">
      <Loadable state={state} rows={4}>
        {(data) => <Content levels={data.levels} reload={state.reload} />}
      </Loadable>
    </PanelShell>
  );
}
