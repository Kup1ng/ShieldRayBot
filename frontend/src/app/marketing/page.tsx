import type { Metadata } from "next";

import { MarketingHubPage } from "@/panel/pages/marketing/MarketingHubPage";

export const metadata: Metadata = { title: "بازاریابی · ShieldRay" };

export default function Page() {
  return <MarketingHubPage />;
}
