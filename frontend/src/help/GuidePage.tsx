"use client";

/** One page of the guide: the home page (`topic` is null) or a topic, in the shell with its sidebar and contents. */

import { Chip } from "@heroui/react";

import { Icon } from "@/icons/Icon";
import { LinkButton } from "@/panel/pages/home/ui";
import { GlassSection, PageHeader } from "@/panel/ui/Page";
import { SettingsLinkRow } from "@/panel/ui/SettingsRow";

import { groupTone, groupTopics, HELP_BRAND, roleLabel, topicHref, topicIcon, type HelpTopic } from "./catalog";
import { GuideBody } from "./GuideBody";
import { HelpShell } from "./HelpShell";
import { headingsOf, type GuideBlock } from "./markdown";
import { OnThisPage } from "./OnThisPage";

const HOME_SUMMARY = "آموزش ساده و مرتب برای مالک، نماینده و بقیه نقش‌ها؛ از فهرست کناری یا جستجو موضوع را پیدا کنید.";

/** The panel page a topic explains; the guide's own pages point nowhere. */
function panelLink(topic: HelpTopic): string | null {
  return topic.panel && !topic.panel.startsWith("/help") ? topic.panel : null;
}

function Audience({ roles }: { roles: string[] }) {
  if (!roles.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
      <span>مخاطب:</span>
      {roles.map((role) => (
        <Chip key={role} size="sm" variant="soft">
          <Chip.Label>{roleLabel(role)}</Chip.Label>
        </Chip>
      ))}
    </div>
  );
}

function PagerLink({ topic, direction }: { topic: HelpTopic; direction: "prev" | "next" }) {
  const isNext = direction === "next";
  const arrow = <Icon name={isNext ? "solar:alt-arrow-left-linear" : "solar:alt-arrow-right-linear"} size={20} className="shrink-0 text-muted" />;
  return (
    <a
      href={topicHref(topic)}
      className="inset-tile flex min-w-0 flex-1 items-center gap-3 rounded-lg px-4 py-3 text-start outline-none hover:bg-surface-secondary focus-visible:ring-2 focus-visible:ring-focus"
    >
      {isNext ? null : arrow}
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="text-xs text-muted">{isNext ? "بعدی" : "قبلی"}</span>
        <span className="truncate text-sm font-semibold text-foreground">{topic.title}</span>
      </span>
      {isNext ? arrow : null}
    </a>
  );
}

function Pager({ prev, next }: { prev: HelpTopic | null; next: HelpTopic | null }) {
  if (!prev && !next) return null;
  return (
    <nav aria-label="صفحهٔ قبل و بعد" className="flex flex-col gap-3 sm:flex-row">
      {prev ? <PagerLink topic={prev} direction="prev" /> : <span className="hidden flex-1 sm:block" />}
      {next ? <PagerLink topic={next} direction="next" /> : <span className="hidden flex-1 sm:block" />}
    </nav>
  );
}

function AllTopics({ topics }: { topics: HelpTopic[] }) {
  return (
    <GlassSection title="همه موضوعات" description="دسته‌بندی‌شده؛ هر موضوع یک صفحهٔ کوتاه و گام‌به‌گام است.">
      {groupTopics(topics).map((group) => (
        <div key={group.title} className="flex flex-col gap-3">
          <h4 className="text-sm font-semibold text-foreground">{group.title}</h4>
          <div className="grid gap-3 md:grid-cols-2">
            {group.topics.map((topic) => (
              <SettingsLinkRow key={topic.id} href={topicHref(topic)} icon={topicIcon(topic.icon)} tone={groupTone(topic.nav_group)} title={topic.title} summary={topic.summary} />
            ))}
          </div>
        </div>
      ))}
    </GlassSection>
  );
}

type GuidePageProps = { topics: HelpTopic[]; topic: HelpTopic | null; blocks: GuideBlock[] };

export function GuidePage({ topics, topic, blocks }: GuidePageProps) {
  const index = topic ? topics.findIndex((item) => item.id === topic.id) : -1;
  const panel = topic ? panelLink(topic) : null;
  const title = topic?.title ?? HELP_BRAND;
  return (
    <HelpShell topics={topics} currentId={topic?.id ?? ""} title={`${title} · ${HELP_BRAND}`}>
      <div className="mx-auto flex w-full max-w-[860px] flex-col">
        <PageHeader
          icon={topic ? topicIcon(topic.icon) : "solar:book-2-linear"}
          tone={topic ? groupTone(topic.nav_group) : "purple"}
          title={title}
          description={topic?.summary ?? HOME_SUMMARY}
          actions={
            panel ? (
              <LinkButton href={panel}>
                <Icon name="solar:arrow-left-up-linear" size={18} />
                باز کردن در پنل
              </LinkButton>
            ) : null
          }
        />
        <div className="flex flex-col gap-6">
          <GlassSection>
            {topic ? <Audience roles={topic.roles} /> : null}
            <GuideBody blocks={blocks} />
          </GlassSection>
          {topic ? <Pager prev={topics[index - 1] ?? null} next={topics[index + 1] ?? null} /> : <AllTopics topics={topics} />}
        </div>
      </div>
      <OnThisPage headings={headingsOf(blocks)} />
    </HelpShell>
  );
}
