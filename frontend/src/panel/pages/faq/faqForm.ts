/** Draft of one FAQ question and the form fields it posts. */

import { formWithButtons, rowsFromPreset } from "../messageButtons/buttonRows";
import type { ButtonRow } from "../messageButtons/types";
import type { FaqData, FaqItem, FaqStyleOption } from "./types";

export type FaqDraft = {
  question: string;
  answer: string;
  style: string;
  emojiId: string;
  active: boolean;
  rows: ButtonRow[];
};

export function draftFor(item: FaqItem | null, data: Pick<FaqData, "inherit_style" | "button_max">): FaqDraft {
  if (!item) return { question: "", answer: "", style: data.inherit_style, emojiId: "", active: true, rows: [] };
  return {
    question: item.question,
    answer: item.answer,
    style: item.button_style === null ? data.inherit_style : item.button_style,
    emojiId: item.icon_custom_emoji_id,
    active: item.is_active,
    rows: rowsFromPreset({ id: 0, name: "", buttons: item.buttons }, data.button_max),
  };
}

/** The question's form: plain fields, then the repeated `btn_*` rows exactly as the group message sends them. */
export function faqForm(draft: FaqDraft): FormData {
  return formWithButtons(
    {
      question: draft.question.trim(),
      answer: draft.answer,
      button_style: draft.style,
      icon_custom_emoji_id: draft.emojiId.trim(),
      is_active: draft.active ? "1" : "",
    },
    draft.rows,
  );
}

/** The colour choices: «like the other questions» first, then the server's list. */
export function styleChoices(data: Pick<FaqData, "inherit_style" | "style_options">): FaqStyleOption[] {
  const rest = data.style_options.filter((option) => option.value !== data.inherit_style);
  return [{ value: data.inherit_style, label: "مثل بقیهٔ سوال‌ها" }, ...rest];
}

/** The answer's text without its tags, for the preview; the markup is parsed in a detached document and never shown. */
export function plainAnswer(html: string): string {
  if (!html.includes("<")) return html;
  return new DOMParser().parseFromString(html, "text/html").body.textContent ?? "";
}
