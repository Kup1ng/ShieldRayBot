import type { Metadata } from "next";

import { ChannelsPage } from "@/panel/pages/marketing/channels/ChannelsPage";

export const metadata: Metadata = { title: "کانال‌ها · ShieldRay" };

export default function Page() {
  return <ChannelsPage />;
}
