"use client";

import { Button } from "@heroui/react";

import { Icon } from "@/icons/Icon";

import { followLocation } from "../../core/actions";

export const TOOLS_PATH = "/tools";

/** The way back from a tool page to the list (an outline button, as on the edit pages). */
export function BackToTools() {
  return (
    <Button variant="outline" className="!h-12 !rounded-lg" onPress={() => followLocation(TOOLS_PATH)}>
      <Icon name="solar:arrow-right-linear" size={20} />
      ابزار و پاکسازی
    </Button>
  );
}
