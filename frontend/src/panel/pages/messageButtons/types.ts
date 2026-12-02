/** Shapes of the button editor data the group-message page and the direct-message dialog receive (app/services/message_buttons.py). */

export type ButtonTarget = { value: string; label: string };
export type ButtonTargetGroup = { label: string; targets: ButtonTarget[] };

export type ButtonTone = "default" | "primary" | "success" | "danger";
export type ButtonStyleOption = { value: string; label: string; tone: ButtonTone };

export type PlanChoice = { id: number; name: string };

export type PresetButton = { target: string; label: string; url: string; style: string; plan: string | number | null };
export type ButtonPreset = { id: number; name: string; buttons: PresetButton[] };

export type ButtonEditorData = {
  button_target_groups: ButtonTargetGroup[];
  button_styles: ButtonStyleOption[];
  /** Most buttons one message carries. */
  button_max: number;
  button_presets: ButtonPreset[];
  button_preset_limit: number;
  /** Plans a «plan» button may open; the direct-message editor has none. */
  button_plans?: PlanChoice[];
};

/** One button of the draft. `key` only identifies the row on screen; it is never sent. */
export type ButtonRow = { key: number; target: string; label: string; url: string; style: string; plan: string };

/** One button of the Telegram preview. */
export type PreviewButton = { key: number; label: string; tone: ButtonTone };
