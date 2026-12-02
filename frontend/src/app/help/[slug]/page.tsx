import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { HELP_BRAND } from "@/help/catalog";
import { loadPageBody, loadTopics } from "@/help/content";
import { GuidePage } from "@/help/GuidePage";
import { splitBlocks } from "@/help/markdown";

// Only the topics of the catalog exist; anything else is a 404 from the server that serves the export.
export const dynamicParams = false;

type Params = { params: Promise<{ slug: string }> };

export function generateStaticParams() {
  return loadTopics().map((topic) => ({ slug: topic.slug }));
}

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const { slug } = await params;
  const topic = loadTopics().find((item) => item.slug === slug);
  return topic ? { title: `${topic.title} · ${HELP_BRAND}`, description: topic.summary } : {};
}

export default async function Page({ params }: Params) {
  const { slug } = await params;
  const topics = loadTopics();
  const topic = topics.find((item) => item.slug === slug);
  if (!topic) notFound();
  return <GuidePage topics={topics} topic={topic} blocks={splitBlocks(loadPageBody(topic.id))} />;
}
