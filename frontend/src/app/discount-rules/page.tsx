import type { Metadata } from "next";

import { DiscountRulesPage } from "@/panel/pages/marketing/DiscountRulesPage";

export const metadata: Metadata = { title: "تخفیف خودکار · ShieldRay" };

export default function Page() {
  return <DiscountRulesPage />;
}
