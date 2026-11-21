"use client";

/**
 * A guide page's body: HeroUI Pro's `Markdown` for the text, a `Notice` for the `:::tip` boxes.
 * Raw HTML in the source is shown as text (react-markdown's default), never rendered.
 */

import { Markdown } from "@heroui-pro/react/markdown";
import type { ComponentProps, ReactNode } from "react";

import { Notice } from "@/panel/ui/States";

import type { CalloutTone, GuideBlock } from "./markdown";
import { resolveGuideLink } from "./markdown";

type MarkdownComponents = NonNullable<ComponentProps<typeof Markdown>["components"]>;

const CALLOUTS: Record<CalloutTone, { tone: "accent" | "success" | "warning" | "danger"; title: string }> = {
  tip: { tone: "success", title: "نکته" },
  warn: { tone: "warning", title: "هشدار" },
  error: { tone: "danger", title: "خطای رایج" },
  info: { tone: "accent", title: "راهنما" },
};

function GuideLink({ href, children }: { href?: string; children?: ReactNode }) {
  const link = resolveGuideLink(href);
  if (!link) return <>{children}</>;
  if (link.external) {
    return (
      <a href={link.href} target="_blank" rel="noopener noreferrer">
        {children}
      </a>
    );
  }
  return <a href={link.href}>{children}</a>;
}

/** Only same-site images: a page of the guide never loads a picture from another host. */
function GuideImage({ src, alt }: { src?: string | Blob; alt?: string }) {
  const link = typeof src === "string" ? resolveGuideLink(src) : null;
  if (!link || link.external || link.href.startsWith("#")) return null;
  return <img src={link.href} alt={alt ?? ""} loading="lazy" className="max-w-full rounded-lg" />;
}

/** A table scrolls sideways on a phone instead of squashing its columns. */
function GuideTable({ children }: { children?: ReactNode }) {
  return (
    <div role="region" aria-label="جدول" tabIndex={0} className="mb-3 overflow-x-auto rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-focus">
      <table className="min-w-[520px] !mb-0">{children}</table>
    </div>
  );
}

// Declared once so the memoised Markdown blocks keep their components between renders.
const COMPONENTS: MarkdownComponents = { a: GuideLink, img: GuideImage, table: GuideTable };

function GuideMarkdown({ text }: { text: string }) {
  return <Markdown components={COMPONENTS}>{text}</Markdown>;
}

function BlockView({ block }: { block: GuideBlock }) {
  if (block.kind === "callout") {
    const { tone, title } = CALLOUTS[block.tone];
    return (
      <Notice tone={tone} title={title}>
        <GuideMarkdown text={block.text} />
      </Notice>
    );
  }
  return (
    <div id={block.heading?.id} className="scroll-mt-24">
      <GuideMarkdown text={block.text} />
    </div>
  );
}

export function GuideBody({ blocks }: { blocks: GuideBlock[] }) {
  return (
    <div className="help-article flex flex-col gap-4">
      {blocks.map((block, index) => (
        <BlockView key={index} block={block} />
      ))}
    </div>
  );
}
