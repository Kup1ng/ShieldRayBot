import type { Metadata } from "next";

import { ReviewChargesPage } from "@/panel/pages/resellers/ReviewChargesPage";

export const metadata: Metadata = { title: "هزینه‌های منتظر تصمیم · ShieldRay" };

export default function Page() {
  return <ReviewChargesPage />;
}
