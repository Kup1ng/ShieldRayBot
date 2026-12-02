import type { Metadata } from "next";

import { SystemHealthPage } from "@/panel/pages/tools/SystemHealthPage";

export const metadata: Metadata = { title: "سلامت سیستم · ShieldRay" };

export default function Page() {
  return <SystemHealthPage />;
}
