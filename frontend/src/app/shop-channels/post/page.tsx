import type { Metadata } from "next";

import { PostDetailPage } from "@/panel/pages/marketing/channels/PostDetailPage";

export const metadata: Metadata = { title: "پست کانال · ShieldRay" };

export default function Page() {
  return <PostDetailPage />;
}
