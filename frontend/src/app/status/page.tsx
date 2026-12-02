import type { Metadata } from "next";

import { StatusPage } from "@/components/status/StatusPage";

// The server writes the real title and the notice into the page it serves (app/api/notice_page.py).
export const metadata: Metadata = { title: "وضعیت · ShieldRay" };

export default function Page() {
  return <StatusPage />;
}
