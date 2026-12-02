/** Shapes of GET /api/panel/faq (the owner's «سوالات متداول» of the customer area). */

import type { ButtonEditorData, PresetButton } from "../messageButtons/types";

export type FaqItem = {
  id: number;
  question: string;
  /** Telegram HTML as stored. */
  answer: string;
  answer_text: string;
  /** null = inherit the shop's colour, "" = Telegram default, otherwise a style value. */
  button_style: string | null;
  /** "" or digits. */
  icon_custom_emoji_id: string;
  is_active: boolean;
  view_count: number;
  ticket_count: number;
  buttons: PresetButton[];
};

export type FaqStyleOption = { value: string; label: string };

export type FaqData = ButtonEditorData & {
  items: FaqItem[];
  max_items: number;
  can_add: boolean;
  has_legacy: boolean;
  /** The value that posts «inherit the shop's colour». */
  inherit_style: string;
  style_options: FaqStyleOption[];
};
