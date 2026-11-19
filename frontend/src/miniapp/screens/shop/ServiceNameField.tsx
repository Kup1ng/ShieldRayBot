"use client";

import { Button, FieldError, InputGroup, TextField, Tooltip } from "@heroui/react";

import { Icon } from "@/icons/Icon";

import { faDigits } from "../../core/format";
import { NAME_INPUT_MAX, NAME_MAX, NAME_MIN, randomServiceName, serviceNameProblem } from "./serviceName";

type ServiceNameFieldProps = {
  value: string;
  onChange: (value: string) => void;
  /** The shop makes the buyer name the service; otherwise a blank field keeps the shop's own naming. */
  required: boolean;
  /** The order already carries its name (a payment was started); it cannot change any more. */
  locked: boolean;
  /** Show the rule that failed (after the customer tried to pay). */
  showProblem: boolean;
};

const RULES = ["فقط حروف کوچک و اعداد انگلیسی و _", `با یک حرف شروع شود؛ ${faDigits(NAME_MIN)} تا ${faDigits(NAME_MAX)} نویسه و بدون فاصله`];

/** Figma "New service" step 2: «نام سرویس» with its icon, a random-name button inside the field, and the rules under it. */
export function ServiceNameField({ value, onChange, required, locked, showProblem }: ServiceNameFieldProps) {
  const problem = showProblem && (required || value.trim()) ? serviceNameProblem(value) : null;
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
        <InputGroup className="!h-14 !rounded-lg">
          <InputGroup.Prefix>
            <Icon name="solar:user-id-linear" size={24} className="text-muted" />
          </InputGroup.Prefix>
          {/* dir="auto": the empty field follows the page, a typed Latin name reads left to right. */}
          <InputGroup.Input placeholder="نام سرویس" dir="auto" autoComplete="off" autoCapitalize="none" spellCheck={false} className="text-start" />
          <InputGroup.Suffix>
            <Tooltip delay={600}>
              <Button isIconOnly size="sm" variant="ghost" aria-label="نام تصادفی" isDisabled={locked} onPress={() => onChange(randomServiceName())}>
                <Icon name="solar:shuffle-linear" size={20} />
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
        <ul className="flex list-disc flex-col gap-1 ps-5 text-xs text-muted marker:text-muted">
          {RULES.map((rule) => (
            <li key={rule}>{rule}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
