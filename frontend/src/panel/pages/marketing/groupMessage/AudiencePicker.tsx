"use client";

/** Who gets the message: a group bar over segment cards, the filters that segment takes, and the live count. */

import { Button, Radio, RadioGroup } from "@heroui/react";
import { Segment } from "@heroui-pro/react";
import type { ReactNode } from "react";

import { Icon } from "@/icons/Icon";

import { fa } from "../../../core/format";
import { FormGrid, MoneyInput, SelectInput, SwitchInput, TextInput } from "../../../ui/Fields";
import { chooseGroup, chooseSegment, findSegment, reachCount, segmentIcon } from "./audience";
import type { AudienceDraft, CountState, GroupMessageData, SegmentGroup } from "./types";

type PickerProps = {
  data: GroupMessageData;
  draft: AudienceDraft;
  onChange: (next: AudienceDraft) => void;
  count: CountState;
  onRetry: () => void;
};

function GroupBar({ groups, value, onChange }: { groups: SegmentGroup[]; value: string; onChange: (key: string) => void }) {
  if (groups.length < 2) return null;
  return (
    <div className="overflow-x-auto">
      <Segment size="sm" aria-label="گروه مخاطبان" selectedKey={value} onSelectionChange={(key) => onChange(String(key))}>
        {groups.map((group) => (
          <Segment.Item key={group.key} id={group.key}>
            {group.label}
          </Segment.Item>
        ))}
      </Segment>
    </div>
  );
}

function SegmentCards({ group, value, onChange }: { group: SegmentGroup | undefined; value: string; onChange: (key: string) => void }) {
  if (!group) return null;
  return (
    <RadioGroup aria-label="مخاطبان پیام" value={value} onChange={onChange} className="grid gap-3 sm:grid-cols-2">
      {group.segments.map((segment) => (
        <Radio key={segment.key} value={segment.key} className="inset-tile min-w-0 rounded-lg p-3 data-[selected=true]:ring-2 data-[selected=true]:ring-accent">
          <Radio.Content className="flex items-start gap-3">
            <Radio.Control className="mt-0.5 shrink-0">
              <Radio.Indicator />
            </Radio.Control>
            <span className="flex min-w-0 flex-col gap-0.5">
              <span className="flex items-center gap-2 text-sm font-medium whitespace-nowrap text-foreground">
                <Icon name={segmentIcon(segment.key)} size={18} className="shrink-0 text-muted" />
                {segment.label}
              </span>
              <span className="text-xs leading-5 whitespace-normal text-muted">{segment.hint}</span>
            </span>
          </Radio.Content>
        </Radio>
      ))}
    </RadioGroup>
  );
}

/** The line under the picker: the count, a counting state, or why this audience cannot be sent to. */
function CountLine({ count, limit, onRetry }: { count: CountState; limit: number | null; onRetry: () => void }) {
  let body: ReactNode;
  if (count.status === "ready") {
    const reach = reachCount(count.count, limit);
    body = (
      <>
        <span className="text-sm font-semibold text-foreground">
          به <bdi className="num">{fa(reach)}</bdi> نفر می‌رسد
        </span>
        {count.label ? <span className="text-xs text-muted">{count.label}</span> : null}
      </>
    );
  } else if (count.status === "error") {
    body = (
      <>
        <span className="text-sm text-danger">{count.message}</span>
        {count.retryable ? (
          <Button size="sm" variant="ghost" onPress={onRetry}>
            <Icon name="solar:refresh-linear" size={16} />
            تلاش دوباره
          </Button>
        ) : null}
      </>
    );
  } else {
    body = <span className="text-sm text-muted">در حال شمارش مخاطبان…</span>;
  }
  return (
    <div role="status" aria-live="polite" className="inset-tile flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg p-3">
      {body}
    </div>
  );
}

export function AudiencePicker({ data, draft, onChange, count, onRetry }: PickerProps) {
  const groups = data.segment_groups;
  const segment = findSegment(groups, draft.segment);
  const group = groups.find((item) => item.key === draft.group) ?? groups[0];
  const plans = [{ id: "", label: "همهٔ پلن‌ها" }, ...data.audience_plans.map((plan) => ({ id: String(plan.id), label: plan.name }))];
  const patch = (change: Partial<AudienceDraft>) => onChange({ ...draft, ...change });
  const showDays = Boolean(segment && segment.days > 0);
  const showFilters = Boolean(segment?.filters);
  return (
    <div className="flex flex-col gap-4">
      <GroupBar groups={groups} value={group?.key ?? ""} onChange={(key) => onChange(chooseGroup(draft, groups, key))} />
      <SegmentCards group={group} value={draft.segment} onChange={(key) => onChange(chooseSegment(draft, groups, key))} />
      {showDays || showFilters ? (
        <FormGrid>
          {showDays ? (
            <TextInput
              type="number"
              label="تعداد روز"
              value={draft.days}
              onChange={(days) => patch({ days })}
              min={data.days_min}
              max={data.days_max}
              help={`بین ${fa(data.days_min)} تا ${fa(data.days_max)} روز`}
            />
          ) : null}
          {showFilters ? (
            <SelectInput label="فقط دارندگان پلن" value={draft.planId} options={plans} onChange={(planId) => patch({ planId })} />
          ) : null}
          {showFilters ? <MoneyInput label="حداقل موجودی کیف پول" value={draft.minWallet} onChange={(minWallet) => patch({ minWallet })} help="خالی یعنی بدون محدودیت" /> : null}
        </FormGrid>
      ) : null}
      {data.notice_allowed ? (
        <SwitchInput
          label="اطلاع‌رسانی خدماتی"
          help="پیام به کاربرانی هم می‌رسد که پیام‌های تبلیغاتی را خاموش کرده‌اند؛ فقط برای خبر مهم خدمات."
          checked={draft.notice}
          onChange={(notice) => patch({ notice })}
        />
      ) : null}
      <CountLine count={count} limit={data.recipient_limit} onRetry={onRetry} />
      {data.recipient_limit ? <p className="text-xs leading-5 text-muted">هر پیام حداکثر به {fa(data.recipient_limit)} نفر ارسال می‌شود.</p> : null}
    </div>
  );
}
