/**
 * Solar replacements for the glyphs HeroUI parts draw by themselves (chevrons, check marks, close
 * crosses, status icons), so every icon in the panel comes from the one pack.
 */
import { Accordion, Alert, AlertDialog, Checkbox, ListBox, Modal, SearchField, Select } from "@heroui/react";
import type { ComponentProps } from "react";

import { Icon } from "@/icons/Icon";

type AlertStatus = "default" | "accent" | "success" | "warning" | "danger";

const ALERT_ICON: Record<AlertStatus, string> = {
  default: "solar:info-circle-linear",
  accent: "solar:info-circle-linear",
  success: "solar:check-circle-linear",
  warning: "solar:danger-triangle-linear",
  danger: "solar:danger-circle-linear",
};

/** The status icon of an `Alert`; pass the same `status` the alert has. */
export function AlertGlyph({ status = "default" }: { status?: AlertStatus }) {
  return (
    <Alert.Indicator>
      <Icon name={ALERT_ICON[status]} size={20} />
    </Alert.Indicator>
  );
}

// HeroUI clones the child of these indicators to add its class and open/expanded data attribute, so the
// icon sits in a span that can take them (Icon itself only forwards className).
export function SelectChevron() {
  return (
    <Select.Indicator>
      <span>
        <Icon name="solar:alt-arrow-down-linear" size={16} />
      </span>
    </Select.Indicator>
  );
}

export function AccordionChevron() {
  return (
    <Accordion.Indicator>
      <span>
        <Icon name="solar:alt-arrow-down-linear" size={16} />
      </span>
    </Accordion.Indicator>
  );
}

type MarkState = { isSelected?: boolean; isIndeterminate?: boolean };

function renderCheckboxMark(state: MarkState) {
  if (state.isIndeterminate) return <Icon name="solar:minus-linear" size={12} className="text-accent-foreground" />;
  if (state.isSelected) return <Icon name="solar:check-linear" size={14} className="text-accent-foreground" />;
  return null;
}

/** Check mark (or dash when indeterminate) inside a `Checkbox.Control`. */
export function CheckboxMark() {
  return <Checkbox.Indicator>{renderCheckboxMark}</Checkbox.Indicator>;
}

/** Check mark that shows on the selected option of a `ListBox`. */
export function OptionCheck() {
  return <ListBox.ItemIndicator>{(state: MarkState) => (state.isSelected ? <Icon name="solar:check-linear" size={16} /> : null)}</ListBox.ItemIndicator>;
}

export function CloseGlyph({ size = 16, className }: { size?: number; className?: string }) {
  return <Icon name="solar:close-linear" size={size} className={className} />;
}

/** The corner close button of a `Modal`. */
export function ModalClose(props: Omit<ComponentProps<typeof Modal.CloseTrigger>, "children" | "aria-label">) {
  return (
    <Modal.CloseTrigger aria-label="بستن" {...props}>
      <CloseGlyph />
    </Modal.CloseTrigger>
  );
}

/** The corner close button of an `AlertDialog`. */
export function AlertDialogClose(props: Omit<ComponentProps<typeof AlertDialog.CloseTrigger>, "children" | "aria-label">) {
  return (
    <AlertDialog.CloseTrigger aria-label="بستن" {...props}>
      <CloseGlyph />
    </AlertDialog.CloseTrigger>
  );
}

export function SearchGlyph() {
  return (
    <SearchField.SearchIcon>
      <Icon name="solar:magnifer-linear" size={16} />
    </SearchField.SearchIcon>
  );
}

export function SearchClear() {
  return (
    <SearchField.ClearButton>
      <CloseGlyph size={12} className="!size-3" />
    </SearchField.ClearButton>
  );
}
