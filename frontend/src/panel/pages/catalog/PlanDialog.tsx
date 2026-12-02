"use client";

import type { ActionResult } from "../../core/api";
import { FormModal, SelectInput } from "../../ui/Fields";
import { AddonPackCreateForm } from "./AddonPackCreateForm";
import { AddonPackForm, CustomForm, FixedPlanForm, TrialForm, WholesaleForm, type PackDraft } from "./PlanForms";
import type { PlansOverview } from "./types";

/** `category` starts the fixed-plan form inside that category («پلن در این دسته»). */
export type PlanDialogState = { kind: string; category?: string } | null;

const KINDS = [
  { id: "fixed", label: "ثابت" },
  { id: "custom", label: "دلخواه" },
  { id: "trial", label: "تست" },
  { id: "wholesale", label: "فروش عمده" },
  { id: "addon_volume", label: "بسته حجم" },
  { id: "addon_duration", label: "بسته زمان" },
];

/** The unified «افزودن پلن» dialog: the kind decides the form, each posts its own handler. */
export function PlanDialog({ data, state, onChange, onClose, onDone, onCategoryAdded }: { data: PlansOverview; state: PlanDialogState; onChange: (next: PlanDialogState) => void; onClose: () => void; onDone: (result: ActionResult) => void; onCategoryAdded?: () => void }) {
  if (!state) return null;
  const kind = KINDS.some((k) => k.id === state.kind) ? state.kind : KINDS[0].id;
  const common = { data, onDone, onCancel: onClose, onCategoryAdded };

  let form: React.ReactNode;
  if (kind === "trial") form = <TrialForm {...common} />;
  else if (kind === "custom") form = <CustomForm {...common} />;
  else if (kind === "wholesale") form = <WholesaleForm {...common} />;
  else if (kind === "addon_volume" || kind === "addon_duration") form = <AddonPackCreateForm key={kind} {...common} kind={kind === "addon_duration" ? "duration" : "volume"} />;
  else form = <FixedPlanForm {...common} initialCategory={state.category} />;

  return (
    <FormModal isOpen onOpenChange={(open) => !open && onClose()} title="افزودن پلن" description="پلن فروش، تست، دلخواه، عمده یا بستهٔ افزودنی را اینجا بسازید" size="lg">
      <SelectInput label="نوع پلن" value={kind} onChange={(v) => onChange({ kind: v })} options={KINDS} />
      {form}
    </FormModal>
  );
}

/** Dialog that edits one existing add-on pack. */
export function PackDialog({ data, draft, onClose, onDone }: { data: PlansOverview; draft: PackDraft | null; onClose: () => void; onDone: (result: ActionResult) => void }) {
  return (
    <FormModal isOpen={Boolean(draft)} onOpenChange={(open) => !open && onClose()} title="بسته حجم / زمان" description="کاربر می‌تواند حجم یا زمان بخرد و به سرویس فعلی‌اش اضافه کند" size="md">
      {draft ? <AddonPackForm key={draft.id} data={data} initial={draft} onDone={onDone} onCancel={onClose} /> : null}
    </FormModal>
  );
}
