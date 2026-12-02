"use client";

import { toast } from "@heroui/react";
import { useMemo } from "react";

import { CopyGlyph, useCopyFeedback } from "@/components/ui/CopyFeedback";

import { tokenProblem, tokensIn } from "./logic";

type TokenItem = ReturnType<typeof tokensIn>[number];

const TOKEN_SHOWN_MAX = 64;

/** One placeholder chip; a tap copies it and a green check shows beside it for a moment. */
function TokenChip({ item }: { item: TokenItem }) {
  const { copied, copy } = useCopyFeedback();
  const onCopy = async () => {
    if (!(await copy(item.token))) toast.danger("کپی انجام نشد؛ متغیر را دستی بنویسید.");
  };
  return (
    <button
      type="button"
      dir="ltr"
      disabled={!item.valid}
      onClick={() => void onCopy()}
      title={item.valid ? `${item.title} — برای کپی کلیک کنید` : item.malformed ? "قالب متغیر نادرست است" : "در این بخش پشتیبانی نمی‌شود"}
      aria-label={`${item.token}: ${item.valid ? (item.used ? "معتبر" : "استفاده‌نشده") : "نامعتبر"}`}
      className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 font-mono outline-none focus-visible:ring-2 focus-visible:ring-focus ${
        !item.valid ? "border-danger text-danger" : item.used ? "border-success text-success" : "border-border text-muted hover:bg-surface-secondary"
      }`}
    >
      {item.token.length > TOKEN_SHOWN_MAX ? `${item.token.slice(0, TOKEN_SHOWN_MAX - 3)}...` : item.token}
      {item.valid ? <CopyGlyph copied={copied} size={12} /> : null}
    </button>
  );
}

/**
 * The placeholders a text may use, as copyable chips, and a warning when it uses one this section
 * does not support. The server keeps its own check; this only shows the problem while typing.
 */
export function TokenHints({ text, allowed }: { text: string; allowed: Record<string, string> }) {
  const tokens = useMemo(() => tokensIn(text, allowed), [text, allowed]);
  const problem = tokenProblem(tokens);
  return (
    <div className="flex flex-col gap-1">
      {problem ? (
        <p role="alert" className="text-xs text-danger">
          {problem}
        </p>
      ) : null}
      <details className="text-xs text-muted">
        <summary className="w-fit cursor-pointer select-none text-accent">متغیرهای قابل استفاده</summary>
        <ul className="mt-2 flex flex-wrap gap-1.5" aria-label="متغیرها">
          {tokens.map((item) => (
            <li key={item.token}>
              <TokenChip item={item} />
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
