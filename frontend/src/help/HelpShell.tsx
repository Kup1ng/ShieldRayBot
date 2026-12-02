"use client";

/**
 * The public frame of the guide: the panel's look (crystal backdrop, floating glass sidebar, glass top
 * bar) with no session behind it. The sidebar lists the topics in the catalog's order, filtered by a
 * search box; on a phone it is the drawer the menu button opens.
 */

import { Button, SearchField } from "@heroui/react";
import { AppLayout, Navbar, Sidebar } from "@heroui-pro/react";
import { useState, type ReactNode } from "react";

import { BrandMark } from "@/components/shell/BrandMark";
import { CrystalBackdrop } from "@/components/shell/CrystalBackdrop";
import { ThemeToggle } from "@/components/shell/ThemeToggle";
import { SearchClear, SearchGlyph } from "@/components/ui/Glyphs";
import { Icon } from "@/icons/Icon";

import { groupTopics, HELP_BRAND, HELP_ROOT, topicHref, topicIcon, type HelpTopic } from "./catalog";
import { searchTopics } from "./search";

const PANEL_HOME = "/home";

function TopicItems({ topics, currentId }: { topics: HelpTopic[]; currentId: string }) {
  return (
    <>
      {topics.map((topic) => (
        <Sidebar.MenuItem key={topic.id} id={topic.id} href={topicHref(topic)} textValue={topic.title} isCurrent={topic.id === currentId}>
          <Sidebar.MenuIcon>
            <Icon name={topicIcon(topic.icon)} size={20} />
          </Sidebar.MenuIcon>
          <Sidebar.MenuLabel>{topic.title}</Sidebar.MenuLabel>
        </Sidebar.MenuItem>
      ))}
    </>
  );
}

function TopicMenu({ topics, currentId, query }: { topics: HelpTopic[]; currentId: string; query: string }) {
  if (query.trim()) {
    const hits = searchTopics(query, topics);
    if (!hits.length) return <p className="px-3 py-2 text-sm text-muted">نتیجه‌ای پیدا نشد. کلمهٔ ساده‌تری مثل «رسید» یا «پلن» را امتحان کنید.</p>;
    return (
      <Sidebar.Group>
        <Sidebar.GroupLabel>نتایج جستجو</Sidebar.GroupLabel>
        <Sidebar.Menu aria-label="نتایج جستجو" showGuideLines={false}>
          <TopicItems topics={hits} currentId={currentId} />
        </Sidebar.Menu>
      </Sidebar.Group>
    );
  }
  return (
    <>
      {groupTopics(topics).map((group) => (
        <Sidebar.Group key={group.title}>
          <Sidebar.GroupLabel>{group.title}</Sidebar.GroupLabel>
          <Sidebar.Menu aria-label={group.title} showGuideLines={false}>
            <TopicItems topics={group.topics} currentId={currentId} />
          </Sidebar.Menu>
        </Sidebar.Group>
      ))}
    </>
  );
}

function SidebarBrand() {
  return (
    <a href={HELP_ROOT} className="flex items-center gap-2.5 rounded-lg px-1 py-2 outline-none focus-visible:ring-2 focus-visible:ring-focus">
      <BrandMark size={34} />
      <span className="flex min-w-0 flex-col">
        <span className="truncate text-base font-semibold text-foreground">{HELP_BRAND}</span>
        <span className="truncate text-xs text-muted">آموزش وب‌پنل و ربات</span>
      </span>
    </a>
  );
}

function TopicSearch({ query, onChange }: { query: string; onChange: (value: string) => void }) {
  return (
    <div role="search" className="px-1 pb-2">
      <SearchField value={query} onChange={onChange} className="w-full" aria-label="جستجو در راهنما">
        <SearchField.Group>
          <SearchGlyph />
          <SearchField.Input placeholder="مثلاً رسید، پلن، نماینده…" autoComplete="off" />
          <SearchClear />
        </SearchField.Group>
      </SearchField>
    </div>
  );
}

type BodyProps = { topics: HelpTopic[]; currentId: string; query: string; onQuery: (value: string) => void };

function SidebarBody({ topics, currentId, query, onQuery }: BodyProps) {
  return (
    <>
      <Sidebar.Header>
        <SidebarBrand />
      </Sidebar.Header>
      <Sidebar.Content>
        <TopicSearch query={query} onChange={onQuery} />
        <TopicMenu topics={topics} currentId={currentId} query={query} />
      </Sidebar.Content>
    </>
  );
}

function TopBar({ title }: { title: string }) {
  return (
    // Auto width lets the side margins come out of the column instead of overflowing it (same as the panel's bar).
    <Navbar maxWidth="full" className="glass !mx-3 !mt-3 !h-[64px] !w-auto !rounded-xl md:!mx-4 md:!mt-4">
      <Navbar.Header className="gap-2 px-3">
        <AppLayout.MenuToggle aria-label="فهرست راهنما">
          <Icon name="solar:hamburger-menu-linear" size={22} />
        </AppLayout.MenuToggle>
        <h1 className="sr-only">{title}</h1>
        <Navbar.Spacer />
        <Navbar.Content className="gap-1">
          <Button variant="ghost" aria-label="بازگشت به پنل" className="!h-10 gap-2 px-3 text-sm" onPress={() => window.location.assign(PANEL_HOME)}>
            <Icon name="solar:home-2-linear" size={20} />
            <span className="hidden sm:inline">بازگشت به پنل</span>
          </Button>
          <ThemeToggle />
        </Navbar.Content>
      </Navbar.Header>
    </Navbar>
  );
}

/** `title` names the page for screen readers; the page itself starts with its own header. */
export function HelpShell({ topics, currentId, title, children }: { topics: HelpTopic[]; currentId: string; title: string; children: ReactNode }) {
  const [query, setQuery] = useState("");
  const body = <SidebarBody topics={topics} currentId={currentId} query={query} onQuery={setQuery} />;
  return (
    <>
      <CrystalBackdrop />
      <AppLayout
        // Physical right edge, as in the panel: see the .sidebar--right RTL rule in globals.css.
        sidebarSide="right"
        sidebarVariant="floating"
        sidebarCollapsible="none"
        toggleShortcut={false}
        navbar={<TopBar title={title} />}
        sidebar={
          <>
            <Sidebar className="panel-sidebar">{body}</Sidebar>
            <Sidebar.Mobile>{body}</Sidebar.Mobile>
          </>
        }
      >
        <div className="mx-auto w-full max-w-[1280px] px-3 pt-6 pb-10 md:px-6 md:pt-8">{children}</div>
      </AppLayout>
    </>
  );
}
