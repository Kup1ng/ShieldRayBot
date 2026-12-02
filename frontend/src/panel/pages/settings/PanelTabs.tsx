"use client";

/** The pill of web-panel settings tabs. «امنیت» is one of its tabs, on the settings page and on its own page. */

import { Tabs } from "@heroui/react";

export const SECURITY_TAB = "security";
/** The tabs that switch in place on /settings (app/services/users.py PANEL_SETTINGS_TABS). */
export const PANEL_TABS = [
  { key: "general", label: "عمومی" },
  { key: "backup", label: "بکاپ" },
  { key: "pwa", label: "ظاهر و برند" },
  { key: "ssl", label: "دامنه‌ها" },
  { key: "update", label: "آپدیت" },
];
export const PANEL_TAB_KEYS = new Set(PANEL_TABS.map((tab) => tab.key));
const ALL_TABS = [...PANEL_TABS, { key: SECURITY_TAB, label: "امنیت" }];

function tabHref(key: string): string {
  return key === SECURITY_TAB ? "/security" : `/settings?tab=${encodeURIComponent(key)}`;
}

/**
 * `onTab` switches a tab in place; without it, or for «امنیت» (its own page), the browser goes to the
 * tab's address.
 */
export function PanelTabs({ active, onTab }: { active: string; onTab?: (key: string) => void }) {
  const select = (key: string) => {
    if (onTab && key !== SECURITY_TAB) onTab(key);
    else window.location.assign(tabHref(key));
  };
  return (
    <div className="mb-6 min-w-0 overflow-x-auto">
      <Tabs selectedKey={active} onSelectionChange={(key) => select(String(key))}>
        <Tabs.ListContainer>
          <Tabs.List aria-label="تب‌های تنظیمات وب پنل">
            {ALL_TABS.map((tab) => (
              <Tabs.Tab key={tab.key} id={tab.key}>
                {tab.label}
                <Tabs.Indicator />
              </Tabs.Tab>
            ))}
          </Tabs.List>
        </Tabs.ListContainer>
      </Tabs>
    </div>
  );
}
