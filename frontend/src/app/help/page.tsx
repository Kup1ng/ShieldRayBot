import type { Metadata } from "next";

import { INDEX_PAGE, loadPageBody, loadTopics } from "@/help/content";
import { GuidePage } from "@/help/GuidePage";
import { splitBlocks } from "@/help/markdown";

export const metadata: Metadata = {
  title: "راهنمای شیلدری",
  description: "آموزش ساده وب‌پنل و ربات شیلدری برای همه نقش‌ها",
};

export default function Page() {
  return <GuidePage topics={loadTopics()} topic={null} blocks={splitBlocks(loadPageBody(INDEX_PAGE))} />;
}
