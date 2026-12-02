"use client";

/**
 * Text fields that read and show digits the Persian way: the person may type Persian, Arabic-Indic or English
 * digits, the field shows Persian digits (numbers) or the Latin value (identifiers), and the state they feed
 * always holds English digits.
 */

import { SearchField, TextField, type SearchFieldProps, type TextFieldProps } from "@heroui/react";
import { useLayoutEffect, useReducer, useRef } from "react";

import { normalizeNumberText, toLatinDigits, toPersianDigits, type NumberTextOptions } from "@/lib/digits";

type FieldProps = Omit<TextFieldProps, "value" | "onChange" | "type" | "ref"> & {
  /** The value, English digits. */
  value: string;
  onChange: (value: string) => void;
};

/**
 * Keeps the caret where the person was typing when the shown text differs from what they typed (a Persian
 * digit shown for an English one). The mapping is digit for digit, so the length never changes.
 */
function useStableCaret() {
  const root = useRef<HTMLDivElement>(null);
  const wanted = useRef<number | null>(null);
  const [, rerender] = useReducer((count: number) => count + 1, 0);

  useLayoutEffect(() => {
    const at = wanted.current;
    if (at === null) return;
    wanted.current = null;
    const input = root.current?.querySelector("input");
    if (input && document.activeElement === input) input.setSelectionRange(at, at);
  });

  /** Call with the raw text and the function that cleans it, before passing the clean value on. */
  const remember = (raw: string, clean: (text: string) => string) => {
    const input = root.current?.querySelector("input");
    if (!input || document.activeElement !== input || input.selectionStart === null) return;
    wanted.current = clean(raw.slice(0, input.selectionStart)).length;
    rerender();
  };

  return { root, remember };
}

export type NumericTextFieldProps = FieldProps &
  NumberTextOptions & {
    min?: number;
    max?: number;
  };

function rangeProblem(text: string, min: number | undefined, max: number | undefined): string | null {
  if (!text) return null;
  const value = Number(text);
  if (!Number.isFinite(value)) return "یک عدد معتبر وارد کنید.";
  if (min !== undefined && value < min) return `عدد باید حداقل ${min.toLocaleString("fa-IR")} باشد.`;
  if (max !== undefined && value > max) return `عدد باید حداکثر ${max.toLocaleString("fa-IR")} باشد.`;
  return null;
}

/** A number field: typed in any digit script, shown in Persian digits, kept as English digits. */
export function NumericTextField({ value, onChange, decimal = false, negative = false, keepSpaces = false, min, max, ...props }: NumericTextFieldProps) {
  const { root, remember } = useStableCaret();
  const clean = (raw: string) => normalizeNumberText(raw, { decimal, negative, keepSpaces });
  return (
    <TextField
      inputMode={negative ? undefined : decimal ? "decimal" : "numeric"}
      autoComplete="off"
      {...props}
      ref={root}
      value={toPersianDigits(value)}
      onChange={(raw) => {
        remember(raw, clean);
        onChange(clean(raw));
      }}
      validate={min === undefined && max === undefined ? undefined : () => rangeProblem(value, min, max)}
    />
  );
}

/** An identifier field (service name, code, username, link): Persian digits typed in it become English ones. */
export function LatinTextField({ value, onChange, ...props }: FieldProps) {
  const { root, remember } = useStableCaret();
  return (
    <TextField
      {...props}
      ref={root}
      value={value}
      onChange={(raw) => {
        remember(raw, toLatinDigits);
        onChange(toLatinDigits(raw));
      }}
    />
  );
}

/** A search box over identifiers (service names, usernames): Persian digits typed in it become English ones. */
export function LatinSearchField({ value, onChange, ...props }: Omit<SearchFieldProps, "value" | "onChange" | "ref"> & { value: string; onChange: (value: string) => void }) {
  const { root, remember } = useStableCaret();
  return (
    <SearchField
      {...props}
      ref={root}
      value={value}
      onChange={(raw) => {
        remember(raw, toLatinDigits);
        onChange(toLatinDigits(raw));
      }}
    />
  );
}
