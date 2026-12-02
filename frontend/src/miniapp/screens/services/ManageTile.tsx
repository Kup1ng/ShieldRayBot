"use client";

import { Button } from "@heroui/react";

import { IconTile, type TileTone } from "@/components/ui/IconTile";

type ManageTileProps = {
  icon: string;
  tone: TileTone;
  label: string;
  onPress: () => void;
  danger?: boolean;
};

/**
 * One half of the service page's action row («راهنمای اتصال» | «لغو سرویس»): the icon tile above a
 * one-line label, so two fit side by side on the narrowest phone. A lone tile fills the row.
 */
export function ManageTile({ icon, tone, label, onPress, danger }: ManageTileProps) {
  return (
    <Button
      variant="secondary"
      onPress={onPress}
      className="inset-tile !h-auto min-w-0 flex-1 !flex-col !gap-2 !rounded-lg !px-2 !py-3"
    >
      <IconTile icon={icon} tone={tone} />
      <span className={`text-sm font-medium whitespace-nowrap ${danger ? "text-danger" : "text-foreground"}`}>{label}</span>
    </Button>
  );
}
