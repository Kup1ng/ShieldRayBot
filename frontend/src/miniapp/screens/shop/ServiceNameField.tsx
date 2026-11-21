"use client";

import { Button, FieldError, InputGroup, TextField, Tooltip } from "@heroui/react";

import { Icon } from "@/icons/Icon";

import { NAME_INPUT_MAX, NAME_RULE_LINES, randomServiceName, serviceNameProblem } from "./serviceName";

type ServiceNameFieldProps = {
  value: string;
  onChange: (value: string) => void;
  /** The shop makes the buyer name the service; otherwise a blank field keeps the shop's own naming. */
  required: boolean;
  /** The order already carries its name (a payment was started); it cannot change any more. */
  locked: boolean;
  /** Show the rule that failed (after the customer tried to pay). */
  showProblem: boolean;
  /** The server's reason for refusing the name (e.g. already in use); cleared when the name changes. */
  serverProblem?: string;
};

/**
 * Figma "New service" step 2: «نام سرویس» with its icon at the start, a random-name button at the end,
 * and the rules under it; the rule that failed, or the server's reason, shows as the field's error.
 */
export function ServiceNameField({ value, onChange, required, locked, showProblem, serverProblem = "" }: ServiceNameFieldProps) {
  const problem = (showProblem && (required || value.trim()) ? serviceNameProblem(value) : null) || serverProblem || null;
  return (
    <div className="flex flex-col gap-3">
      <TextField
        aria-label="نام سرویس"
        value={value}
        onChange={onChange}
        maxLength={NAME_INPUT_MAX}
        isDisabled={locked}
        isRequired={required}
        isInvalid={Boolean(problem)}
      >
        <InputGroup className="!h-16 !rounded-lg !px-2">
          {/* No dividers: icon, name and the shuffle button share one surface, as in the design. */}
          <InputGroup.Prefix className="!border-0 !ps-2">
            <Icon name="solar:user-id-linear" size={24} className="text-foreground/70" />
          </InputGroup.Prefix>
          {/* The empty field follows the page, so «نام سرویس» sits at the start; a typed Latin name reads left to right. */}
          <InputGroup.Input
            placeholder="نام سرویس"
            dir={value ? "ltr" : "rtl"}
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            className="text-start text-base font-medium placeholder:text-foreground/80"
          />
          <InputGroup.Suffix className="!border-0 !ps-0">
            <Tooltip delay={600}>
              <Button isIconOnly variant="ghost" aria-label="نام تصادفی" isDisabled={locked} onPress={() => onChange(randomServiceName())}>
                <Icon name="solar:shuffle-linear" size={24} />
              </Button>
              <Tooltip.Content>
                <p>نام تصادفی</p>
              </Tooltip.Content>
            </Tooltip>
          </InputGroup.Suffix>
        </InputGroup>
        <FieldError>{problem}</FieldError>
      </TextField>
      {locked ? (
        <p className="text-xs text-muted">نام این سفارش ثبت شده است.</p>
      ) : (
        <ul className="flex list-disc flex-col gap-1.5 ps-5 text-xs leading-5 text-muted marker:text-muted">
          {NAME_RULE_LINES.map((rule) => (
            <li key={rule}>{rule}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
