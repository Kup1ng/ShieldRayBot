import type { Metadata } from "next";

import { DiscountLevelsPage } from "@/panel/pages/resellers/DiscountLevelsPage";

export const metadata: Metadata = { title: "سطح‌های تخفیف · ShieldRay" };

export default function Page() {
  return <DiscountLevelsPage />;
}
