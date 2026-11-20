import type { Metadata } from "next";

import { MyPricesPage } from "@/panel/pages/resellers/MyPricesPage";

export const metadata: Metadata = { title: "قیمت‌های من · ShieldRay" };

export default function Page() {
  return <MyPricesPage />;
}
