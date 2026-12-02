"use client";

import { toast } from "@heroui/react";
import { useState } from "react";

import { PanelError, panelJson } from "../../core/api";
import { usePanelSession } from "../../core/session";
import type { ChannelReply, StartReply, UpdatePayload } from "./types";
import { applyChannelReply, startButton, type StartButton } from "./updateLogic";
import { isBusy, useJob, type Job } from "./useJob";

const STATUS_URL = "/update/status";

export type UpdateActions = {
  view: UpdatePayload;
  job: Job;
  busy: boolean;
  starting: boolean;
  switching: boolean;
  button: StartButton | null;
  start: () => Promise<void>;
  switchChannel: (channel: string) => Promise<void>;
};

function errorText(err: unknown, fallback: string): string {
  return err instanceof PanelError && err.message ? err.message : fallback;
}

/** The update tab's state: the channel's check, the job that installs it, and the two requests that change them. */
export function useUpdateActions(data: UpdatePayload, reload: () => void): UpdateActions {
  const { refresh } = usePanelSession();
  const [view, setView] = useState(data);
  const [seen, setSeen] = useState(data);
  const [starting, setStarting] = useState(false);
  const [switching, setSwitching] = useState(false);
  // A reloaded answer is the newest word of the server; a channel switch only layers on top of it.
  if (seen !== data) {
    setSeen(data);
    setView(data);
  }

  const job = useJob({
    statusUrl: STATUS_URL,
    initial: data.status,
    expectedVersion: () => view.remote_version || "",
    onRestarted: () => {
      // The new build ships new page scripts: load the page again, like the old full reload.
      const note = encodeURIComponent("آپدیت با موفقیت اعمال شد");
      window.location.assign(`/settings?tab=update&ok=${note}`);
    },
    onSettled: (phase, status) => {
      if (phase === "error") toast.danger(status.message || status.error || "آپدیت ناموفق بود");
      void refresh();
      reload();
    },
  });
  const button = startButton(job.phase, view);

  const start = async () => {
    setStarting(true);
    try {
      const reply = await panelJson<StartReply>("/update/start", { target: view.remote_version, force: Boolean(button?.retry) });
      if (!reply.ok) {
        toast.danger(reply.error || "شروع آپدیت ممکن نشد");
        reload();
        return;
      }
      job.follow();
    } catch (err) {
      // The request may have reached the server: read the job's state instead of posting again.
      toast.danger(errorText(err, "خطا در شروع آپدیت — اتصال یا نشست را بررسی کنید"));
      job.follow();
    } finally {
      setStarting(false);
    }
  };

  const switchChannel = async (channel: string) => {
    if (!channel || channel === view.channel) return;
    setSwitching(true);
    try {
      const reply = await panelJson<ChannelReply>("/update/channel", { channel });
      if (!reply.ok) toast.danger(reply.error || "تغییر کانال ممکن نشد");
      else setView((prev) => applyChannelReply(prev, reply));
    } catch (err) {
      toast.danger(errorText(err, "خطا در بررسی آپدیت کانال — اتصال یا نشست را بررسی کنید"));
    } finally {
      setSwitching(false);
    }
  };

  return { view, job, busy: isBusy(job.phase) || starting, starting, switching, button, start, switchChannel };
}
