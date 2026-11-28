import type { Metadata } from "next";

import { ToolsPage } from "@/panel/pages/tools/ToolsPage";

export const metadata: Metadata = { title: "ابزار و پاکسازی · ShieldRay" };

export default function Page() {
  return <ToolsPage />;
}
