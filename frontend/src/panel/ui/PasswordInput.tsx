"use client";

/**
 * The panel's one password / secret field. Passwords are Latin, so the field is left to right and the
 * show/hide eye sits at its right end, inside the field, with padding kept free so it never covers the text.
 */

import { Button, Description, Input, Label, TextField, Tooltip } from "@heroui/react";
import { useState, type ReactNode } from "react";

import { Icon } from "@/icons/Icon";

const SHOW_LABEL = "نمایش رمز";
const HIDE_LABEL = "مخفی کردن رمز";

export type PasswordInputProps = {
  label: ReactNode;
  value: string;
  onChange: (value: string) => void;
  help?: ReactNode;
  placeholder?: string;
  required?: boolean;
  name?: string;
  /** `new-password` by default: a secret being set must not be filled from the browser's saved logins. */
  autoComplete?: string;
  maxLength?: number;
  readOnly?: boolean;
  disabled?: boolean;
  className?: string;
};

export function PasswordInput({ label, value, onChange, help, placeholder, required, name, autoComplete = "new-password", maxLength, readOnly, disabled, className }: PasswordInputProps) {
  const [shown, setShown] = useState(false);
  const toggleLabel = shown ? HIDE_LABEL : SHOW_LABEL;
  return (
    <TextField
      name={name}
      type={shown ? "text" : "password"}
      isRequired={required}
      isReadOnly={readOnly}
      isDisabled={disabled}
      value={value}
      onChange={onChange}
      autoComplete={autoComplete}
      className={`min-w-0 ${className ?? ""}`}
    >
      <Label>{label}</Label>
      <div dir="ltr" className="relative">
        <Input dir="ltr" className="w-full pe-11 text-start" placeholder={placeholder} maxLength={maxLength} autoCapitalize="off" autoCorrect="off" spellCheck={false} />
        <Tooltip delay={600}>
          <Button isIconOnly size="sm" variant="ghost" aria-label={toggleLabel} aria-pressed={shown} onPress={() => setShown((current) => !current)} className="absolute end-1 top-1/2 -translate-y-1/2">
            <Icon name={shown ? "solar:eye-closed-linear" : "solar:eye-linear"} size={20} />
          </Button>
          <Tooltip.Content>
            <p>{toggleLabel}</p>
          </Tooltip.Content>
        </Tooltip>
      </div>
      {help ? <Description>{help}</Description> : null}
    </TextField>
  );
}
