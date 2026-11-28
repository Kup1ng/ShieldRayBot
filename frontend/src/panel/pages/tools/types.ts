/** Payloads of the tools area (`/api/panel/tools`, `/tools/health`, `/tools/maintenance`). */

export type ToolRow = { key: string; label: string; href: string; description: string; icon: string };
export type ToolSection = { label: string; rows: ToolRow[] };
export type ToolsData = { sections: ToolSection[] };

export type StatusTone = "ok" | "warn" | "err" | "neutral" | "";

export type StatusLine = {
  key: string;
  label: string;
  icon: string;
  /** "" is a tool line with no state of its own: no chip. */
  tone: StatusTone;
  tone_label: string;
  summary: string;
  /** "" or a same-site path: the line links there. */
  href: string;
  /** "" or a POST path: the line is a button that posts it. */
  action: string;
  confirm: string;
  confirm_title: string;
  confirm_label: string;
  /** "" or the word the owner must type before the post. */
  confirm_phrase: string;
};

export type StatusGroup = { label: string; items: StatusLine[] };

export type HealthData = { groups: StatusGroup[] };
export type MaintenanceData = { groups: StatusGroup[]; busy: boolean };
