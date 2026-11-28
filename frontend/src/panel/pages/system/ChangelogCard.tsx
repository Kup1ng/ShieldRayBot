"use client";

import { Button } from "@heroui/react";
import { useState } from "react";

import { fa } from "../../core/format";
import { Ltr, StatusChip } from "../../ui/Data";
import { GlassSection } from "../../ui/Page";
import type { Changelog, ChangelogItem } from "./types";
import { CHANGELOG_LIMIT, hasMoreChanges, limitBlocks, toneColor } from "./updateLogic";

function ChangeRow({ item }: { item: ChangelogItem }) {
  return (
    <li className="flex items-start gap-2 text-sm">
      {item.topic ? (
        <span className="shrink-0">
          <StatusChip color={toneColor(item.tone)}>{item.topic}</StatusChip>
        </span>
      ) : null}
      <p className="min-w-0 text-foreground/90">
        {item.text}
        {item.refs.length ? (
          <>
            {" "}
            <Ltr className="text-xs text-muted">{item.refs.join(" ")}</Ltr>
          </>
        ) : null}
      </p>
    </li>
  );
}

/** What the new release changes: the first five changes, the rest behind one button. */
export function ChangelogCard({ changelog }: { changelog: Changelog }) {
  const [expanded, setExpanded] = useState(false);
  if (!changelog.has_notes || !changelog.blocks.length) return null;
  const more = hasMoreChanges(changelog) && !expanded;
  const blocks = expanded ? changelog.blocks : limitBlocks(changelog.blocks, CHANGELOG_LIMIT);
  return (
    <GlassSection title={changelog.title || "تغییرات نسخهٔ جدید"} description={changelog.total ? `${fa(changelog.total)} تغییر` : undefined}>
      <div className="flex flex-col gap-4">
        {blocks.map((block) => (
          <section key={block.version} className="flex flex-col gap-2" aria-label={`نسخهٔ ${block.version}`}>
            <h4 className="text-sm font-semibold text-foreground">
              <Ltr>v{block.version}</Ltr>
            </h4>
            <ul className="flex flex-col gap-2">
              {block.items.map((item, i) => (
                <ChangeRow key={`${i}-${item.text}`} item={item} />
              ))}
            </ul>
          </section>
        ))}
      </div>
      {more ? (
        <Button variant="ghost" fullWidth onPress={() => setExpanded(true)}>
          نمایش همهٔ {fa(changelog.total)} تغییر
        </Button>
      ) : null}
    </GlassSection>
  );
}
