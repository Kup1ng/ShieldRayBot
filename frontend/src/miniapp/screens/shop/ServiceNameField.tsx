"use client";

import { Button, InputGroup, Tooltip } from "@heroui/react";
import { useEffect, useRef } from "react";

import { LatinTextField } from "@/components/ui/DigitFields";
import { Icon } from "@/icons/Icon";

import { NAME_INPUT_MAX, NAME_RULE_LINES, randomServiceName, serviceNameProblem } from "./serviceName";

type ServiceNameFieldProps = {
  value: string;
  onChange: (value: string) => void;
  /** The shop makes the buyer name the service; otherwise a blank field keeps the shop's own naming. */
  required: boolean;
  /** Show the rule that failed (after the customer tried to pay). */
  showProblem: boolean;
  /** The server's reason for refusing the name (e.g. already in use); cleared when the name changes. */
  serverProblem?: string;
  /** Failed attempts to pay; each one brings the field into view with the cursor in it. */
  attempts?: number;
};

/**
 * Figma "New service" step 2: «نام سرویس» with its icon at the start, a random-name button at the end,
 * and the rules under it; a rule that failed, or the server's reason, turns the field's border red (the toast says why).
 */
export function ServiceNameField({ value, onChange, required, showProblem, serverProblem = "", attempts = 0 }: ServiceNameFieldProps) {
  const problem = (showProblem && (required || value.trim()) ? serviceNameProblem(value) : null) || serverProblem || null;
  const input = useRef<HTMLInputElement>(null);
  // The customer tried to pay without a valid name: show them the red field and let them type at once.
  useEffect(() => {
    if (!attempts || !input.current) return;
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    input.current.scrollIntoView({ block: "center", behavior: still ? "auto" : "smooth" });
    input.current.focus({ preventScroll: true });
  }, [attempts]);
  return (
    <div className="flex flex-col gap-3">
      {/* A Latin name: Persian digits typed in it become English ones in the field and the value. */}
      <LatinTextField
        aria-label="نام سرویس"
        value={value}
        onChange={onChange}
        maxLength={NAME_INPUT_MAX}
        isRequired={required}
        isInvalid={Boolean(problem)}
      >
        {/* Invalid: the field's own border turns red (no extra ring) until the name is valid; the toast says why. */}
        <InputGroup className="field--error-border !h-14 !rounded-lg !px-2">
          {/* No dividers: icon, name and the shuffle button share one surface, as in the design. */}
          <InputGroup.Prefix className="!border-0 !ps-2">
            <Icon name="solar:user-id-linear" size={24} className="text-foreground/70" />
          </InputGroup.Prefix>
          {/* The empty field follows the page, so «نام سرویس» sits at the start; a typed Latin name reads left to right. */}
          <InputGroup.Input
            ref={input}
            placeholder="نام سرویس"
            dir={value ? "ltr" : "rtl"}
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            className="px-2 text-start text-base font-medium placeholder:text-foreground/80"
          />
          <InputGroup.Suffix className="!border-0 !ps-1">
            <Tooltip delay={600}>
              <Button isIconOnly variant="ghost" aria-label="نام تصادفی" onPress={() => onChange(randomServiceName())}>
                <Icon name="solar:shuffle-linear" size={24} />
              </Button>
              <Tooltip.Content>
                <p>نام تصادفی</p>
              </Tooltip.Content>
            </Tooltip>
          </InputGroup.Suffix>
        </InputGroup>
      </LatinTextField>
      <ul className="flex list-disc flex-col ps-5 text-xs leading-5 text-muted marker:text-muted">
        {NAME_RULE_LINES.map((rule) => (
          <li key={rule}>{rule}</li>
        ))}
      </ul>
    </div>
  );
}
