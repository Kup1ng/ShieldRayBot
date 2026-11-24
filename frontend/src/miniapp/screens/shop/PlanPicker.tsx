"use client";

import { Chip, Radio, RadioGroup } from "@heroui/react";

import { Icon } from "@/icons/Icon";

import { money } from "../../core/format";
import { haptic } from "../../core/telegram";
import { StepFooter } from "../../ui/flow/StepFooter";
import { hasOffer, priceView } from "./catalogPrice";
import { PriceText } from "./PriceText";
import { Description, hasText, InkSegment, InsetBlock } from "./parts";
import { durationKey, durationOptions, planMetaText, paidPlans, trialPlan, volumeOptions, type PlanKind } from "./planGroups";
import type { Plan } from "./types";

type PlanPickerProps = {
  plans: Plan[];
  plan: Plan | null;
  onSelect: (planId: number) => void;
  onNext: () => void;
};

const KIND_LABELS: Record<PlanKind, string> = { paid: "سرویس اصلی", trial: "سرویس تست" };

/** Figma "New service" step 1: type → duration → volume, then the price pill and «بعدی». */
/** The ink segment holds three choices on a 375px phone; more durations become a radio grid. */
const SEGMENT_MAX = 3;

type GridOption = { value: string; label: string; offer?: boolean };

/**
 * Radio choices in two columns, or one column when a label is a plan's name: every label stays on
 * one line on the narrowest phone (a name too long even for the full row is cut with «…»).
 */
function RadioGrid({ labelledBy, options, value, onChange, wide }: { labelledBy: string; options: GridOption[]; value: string; onChange: (value: string) => void; wide: boolean }) {
  return (
    <RadioGroup aria-labelledby={labelledBy} value={value} onChange={onChange} className={`grid gap-x-4 gap-y-3 ${wide ? "grid-cols-1" : "grid-cols-2"}`}>
      {options.map((option) => (
        <Radio key={option.value} value={option.value} className="min-w-0">
          <Radio.Content className="flex items-start gap-2">
            <Radio.Control className="mt-0.5 shrink-0">
              <Radio.Indicator />
            </Radio.Control>
            <span className="flex min-w-0 items-center gap-1.5">
              <span className="truncate text-sm whitespace-nowrap text-foreground">{option.label}</span>
              {option.offer ? <Icon name="solar:sale-bold" size={18} label="تخفیف‌دار" className="shrink-0 text-success" /> : null}
            </span>
          </Radio.Content>
        </Radio>
      ))}
    </RadioGroup>
  );
}

export function PlanPicker({ plans, plan, onSelect, onNext }: PlanPickerProps) {
  const paid = paidPlans(plans);
  const trial = trialPlan(plans);
  const kind: PlanKind = plan?.is_trial ? "trial" : "paid";
  const durations = durationOptions(plans);
  const duration = plan && !plan.is_trial ? durationKey(plan) : durations[0]?.key ?? "0";
  const volumes = volumeOptions(plans, duration);

  const offer = plan ? priceView(plan) : null;
  const kinds: PlanKind[] = [...(paid.length ? (["paid"] as const) : []), ...(trial ? (["trial"] as const) : [])];

  const chooseKind = (next: string) => {
    if (next === kind) return;
    if (next === "trial" && trial) onSelect(trial.id);
    else if (paid[0]) onSelect(paid[0].id);
  };

  const chooseDuration = (next: string) => {
    if (next === duration) return;
    const first = volumeOptions(plans, next)[0];
    if (first) onSelect(first.plan.id);
  };

  const chooseVolume = (value: string) => {
    const id = Number(value);
    if (id && id !== plan?.id) {
      haptic("select");
      onSelect(id);
    }
  };

  return (
    <>
      {kinds.length > 1 ? (
        <InsetBlock title="انتخاب نوع سرویس" labelId="shop-kind" hint="با سرویس تست، کیفیت اتصال را پیش از خرید امتحان کنید.">
          <InkSegment label="نوع سرویس" options={kinds.map((k) => ({ key: k, label: KIND_LABELS[k] }))} value={kind} onChange={chooseKind} />
        </InsetBlock>
      ) : null}

      {kind === "trial" && trial ? (
        <InsetBlock title="سرویس تست" labelId="shop-trial">
          <div className="flex items-center justify-between gap-3">
            <div className="flex min-w-0 flex-col gap-1">
              <p className="flex items-center gap-2 text-sm font-semibold text-foreground">
                {trial.name}
                <Chip size="sm" variant="soft" color="success">
                  <Chip.Label>تست</Chip.Label>
                </Chip>
              </p>
              <p className="text-xs text-muted">{planMetaText(trial)}</p>
            </div>
            <PriceText quote={trial} className="text-sm text-foreground" />
          </div>
          <Description text={trial.description} />
        </InsetBlock>
      ) : (
        <>
          {durations.length > 1 ? (
            <InsetBlock title="انتخاب زمان سرویس" labelId="shop-duration">
              {durations.length <= SEGMENT_MAX ? (
                <InkSegment label="زمان سرویس" options={durations} value={duration} onChange={chooseDuration} />
              ) : (
                <RadioGrid
                  labelledBy="shop-duration"
                  options={durations.map((option) => ({ value: option.key, label: option.label }))}
                  value={duration}
                  onChange={chooseDuration}
                  wide={false}
                />
              )}
            </InsetBlock>
          ) : null}

          <InsetBlock title="انتخاب حجم سرویس" labelId="shop-volume">
            <RadioGrid
              labelledBy="shop-volume"
              options={volumes.map(({ plan: option, label }) => ({ value: String(option.id), label, offer: hasOffer(option) }))}
              value={plan && !plan.is_trial ? String(plan.id) : ""}
              onChange={chooseVolume}
              wide={volumes.some((option) => option.byName)}
            />
          </InsetBlock>
          {/* A plan without a description (or one of spaces and invisible marks only) has no box at all. */}
          {plan && hasText(plan.description) ? (
            <InsetBlock title="توضیحات پلن" labelId="shop-description">
              <Description text={plan.description} />
            </InsetBlock>
          ) : null}
        </>
      )}

      <StepFooter
        price={
          plan ? (
            // Only the price to pay: a discounted plan is marked in the volume list, never with a struck price here.
            <span className="inline-flex items-baseline gap-1.5">
              <span>قیمت:</span>
              <b className="num font-semibold">
                <bdi>{money(offer?.price)}</bdi>
              </b>
            </span>
          ) : (
            "یک پلن را انتخاب کنید."
          )
        }
        primaryLabel="بعدی"
        onPrimary={onNext}
        primaryDisabled={!plan}
      />
    </>
  );
}
