import type { Metadata } from "next";

import { ChannelDetailPage } from "@/panel/pages/marketing/channels/ChannelDetailPage";

export const metadata: Metadata = { title: "کانال · ShieldRay" };

export default function Page() {
  return <ChannelDetailPage />;
}
