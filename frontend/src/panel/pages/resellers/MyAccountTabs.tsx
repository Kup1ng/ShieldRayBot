"use client";

import { SectionTabs, type SectionLink } from "../../ui/SectionTabs";

export type MyAccountTab = "subscription" | "wallet";

const TABS: SectionLink[] = [
  { key: "subscription", href: "/my-subscription", label: "اشتراک" },
  { key: "wallet", href: "/my-subscription/wallet", label: "کیف پول" },
];

/** The two pages of «اشتراک من»: the package, then the owner's wallet. */
export function MyAccountTabs({ active }: { active: MyAccountTab }) {
  return <SectionTabs label="اشتراک من" items={TABS} active={active} />;
}
