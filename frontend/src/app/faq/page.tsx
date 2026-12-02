import type { Metadata } from "next";

import { FaqPage } from "@/panel/pages/faq/FaqPage";

export const metadata: Metadata = { title: "سوالات متداول · ShieldRay" };

export default function Page() {
  return <FaqPage />;
}
