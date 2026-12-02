"use client";

/** One group message in detail: the counts, why people failed, and a resend to the people who did not get it. */

import { Button } from "@heroui/react";
import { useCallback, useEffect, useState } from "react";

import { Icon } from "@/icons/Icon";

import { run } from "../../../core/actions";
import { PanelError, panelGet } from "../../../core/api";
import { fa } from "../../../core/format";
import { StatusChip } from "../../../ui/Data";
import { CheckInput, FormModal } from "../../../ui/Fields";
import { StatTile } from "../../../ui/Page";
import { ErrorBlock, LoadingBlock, Notice } from "../../../ui/States";
import type { BroadcastDetail, RetryOffer } from "./types";

type Props = { pagePath: string; id: number | null; onClose: () => void; reload: () => void };

type DetailState =
  | { status: "loading" }
  | { status: "ready"; detail: BroadcastDetail }
  | { status: "missing" }
  | { status: "error"; message: string };

const NOT_FOUND = 404;

function useDetail(pagePath: string, id: number): { state: DetailState; retry: () => void } {
  const [state, setState] = useState<DetailState>({ status: "loading" });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    panelGet<BroadcastDetail>(`/api/panel${pagePath}/history/${id}`, { signal: controller.signal })
      .then((detail) => setState({ status: "ready", detail }))
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        if (err instanceof PanelError && err.status === NOT_FOUND) setState({ status: "missing" });
        else setState({ status: "error", message: err instanceof Error ? err.message : "" });
      });
    return () => controller.abort();
  }, [pagePath, id, tick]);
  const retry = useCallback(() => {
    setState({ status: "loading" });
    setTick((n) => n + 1);
  }, []);
  return { state, retry };
}

function Reasons({ detail }: { detail: BroadcastDetail }) {
  const hasAny = detail.reasons.length > 0 || detail.unrecorded > 0;
  if (!hasAny && !detail.review_count) return null;
  return (
    <section className="flex flex-col gap-2" aria-label="دلیل ناموفق بودن">
      <h3 className="text-sm font-semibold">دلیل ناموفق بودن</h3>
      <ul className="flex flex-col gap-2">
        {detail.reasons.map((reason) => (
          <li key={reason.kind} className="inset-tile flex items-start justify-between gap-3 rounded-lg p-3">
            <div className="flex min-w-0 flex-col gap-0.5">
              <span className="text-sm font-medium">{reason.label}</span>
              <span className="text-xs text-muted">{reason.hint}</span>
            </div>
            <span className="num text-sm font-bold">{fa(reason.count)}</span>
          </li>
        ))}
      </ul>
      {detail.unrecorded > 0 ? <p className="text-xs text-muted">{fa(detail.unrecorded)} مورد مربوط به پیش از ثبت دلیل‌هاست و دلیلشان معلوم نیست.</p> : null}
      {detail.review_count > 0 && detail.unknown_hint ? <p className="text-xs text-muted">«نامشخص»: {detail.unknown_hint}</p> : null}
    </section>
  );
}

function Resend({ offer, pagePath, id, onDone }: { offer: RetryOffer; pagePath: string; id: number; onDone: () => void }) {
  const [includeUnknown, setIncludeUnknown] = useState(false);
  const [pending, setPending] = useState(false);
  if (offer.existing_id !== null) {
    return (
      <Notice tone="accent" title="ارسال دوباره در صف است">
        ارسال دوباره این پیام با شمارهٔ <bdi className="num">{fa(offer.existing_id)}</bdi> از پیش در صف ارسال قرار دارد.
      </Notice>
    );
  }
  const canIncludeUnknown = offer.with_unknown > offer.failed;
  const count = includeUnknown && canIncludeUnknown ? offer.with_unknown : offer.failed;
  if (count === 0) return null;
  const resend = async () => {
    setPending(true);
    try {
      const result = await run(`${pagePath}/history/${id}/retry`, { include_unknown: includeUnknown && canIncludeUnknown }, {
        ask: { title: "ارسال دوباره", text: `پیام دوباره برای ${fa(count)} نفر در صف ارسال قرار می‌گیرد.`, confirmLabel: "ارسال دوباره" },
        success: "ارسال دوباره در صف قرار گرفت.",
        refresh: onDone,
      });
      if (result?.ok) onDone();
    } finally {
      setPending(false);
    }
  };
  return (
    <div className="flex flex-col gap-3">
      {canIncludeUnknown ? <CheckInput label="نامشخص‌ها هم" checked={includeUnknown} onChange={setIncludeUnknown} /> : null}
      <div>
        <Button variant="primary" className="button--ink !h-12 !rounded-lg px-6" isPending={pending} onPress={() => void resend()}>
          <Icon name="solar:restart-linear" size={20} />
          ارسال دوباره به {fa(count)} نفر
        </Button>
      </div>
    </div>
  );
}

function DetailBody({ detail, pagePath, onDone }: { detail: BroadcastDetail; pagePath: string; onDone: () => void }) {
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2 text-sm text-muted">
        <span>{detail.audience_label}</span>
        {detail.scheduled_for ? <StatusChip color="default">زمان‌بندی: {detail.scheduled_for}</StatusChip> : null}
        {detail.media_label ? <StatusChip color="default">{detail.media_label}</StatusChip> : null}
      </div>
      <div className="grid grid-cols-2 gap-3">
        <StatTile icon="solar:users-group-rounded-bold" tone="blue" label="کل" value={fa(detail.total)} />
        <StatTile icon="solar:check-circle-bold" tone="green" label="موفق" value={fa(detail.ok_count)} />
        <StatTile icon="solar:close-circle-bold" tone="red" label="ناموفق" value={fa(detail.fail_count)} />
        <StatTile icon="solar:info-circle-bold" tone="yellow" label="نامشخص" value={fa(detail.review_count)} />
      </div>
      <Reasons detail={detail} />
      {detail.retry ? <Resend offer={detail.retry} pagePath={pagePath} id={detail.id} onDone={onDone} /> : null}
    </div>
  );
}

/** Loads one message; it is mounted per message, so a newly opened one always starts from the loading state. */
function DetailLoader({ pagePath, id, onDone }: { pagePath: string; id: number; onDone: () => void }) {
  const { state, retry } = useDetail(pagePath, id);
  return (
    <>
      {state.status === "loading" ? <LoadingBlock rows={3} /> : null}
      {state.status === "missing" ? <Notice tone="warning" title="این پیام پیدا نشد">شاید حذف شده باشد.</Notice> : null}
      {state.status === "error" ? <ErrorBlock message={state.message} onRetry={retry} /> : null}
      {state.status === "ready" ? <DetailBody detail={state.detail} pagePath={pagePath} onDone={onDone} /> : null}
    </>
  );
}

export function GroupMessageDetail({ pagePath, id, onClose, reload }: Props) {
  const done = () => {
    reload();
    onClose();
  };
  return (
    <FormModal isOpen={id !== null} onOpenChange={(open) => !open && onClose()} title="جزئیات پیام گروهی" description={id !== null ? `پیام شمارهٔ ${fa(id)}` : undefined} size="md">
      {id !== null ? <DetailLoader key={id} pagePath={pagePath} id={id} onDone={done} /> : null}
    </FormModal>
  );
}
