import type { Metadata } from "next";

import { MaintenancePage } from "@/panel/pages/tools/MaintenancePage";

export const metadata: Metadata = { title: "نگهداری سرور · ShieldRay" };

export default function Page() {
  return <MaintenancePage />;
}
