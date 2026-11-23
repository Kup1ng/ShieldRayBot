"use client";

import { SearchField } from "@heroui/react";
import { useEffect, useState } from "react";

import { LatinSearchField } from "@/components/ui/DigitFields";
import { SearchClear, SearchGlyph } from "@/components/ui/Glyphs";
import { ScreenTitle } from "@/components/ui/ScreenTitle";

import { useMini } from "../../state/store";
import { ActionButton } from "../../ui/ActionButton";
import { EmptyState, ErrorState, LoadingState } from "../../ui/ScreenState";
import { ServiceListRow } from "./ServiceListRow";
import { useServiceList } from "./useServiceList";

const SEARCH_DEBOUNCE_MS = 350;
const SEARCH_MAX = 64;

/** Figma "My services": the search field, then a box with the customer's services (paged) that fills the screen. */
export function ServicesScreen() {
  const { go, can } = useMini();
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const { list, more, reset } = useServiceList(q);

  useEffect(() => {
    const timer = window.setTimeout(() => setQ(text.trim().slice(0, SEARCH_MAX)), SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [text]);

  const openService = (id: number) => go("service", { serviceId: id });
  const loadingFirst = list.status === "loading" && !list.items.length;

  let body;
  if (loadingFirst) {
    body = <LoadingState />;
  } else if (list.status === "error" && !list.items.length) {
    body = <ErrorState message={list.error} onRetry={reset} />;
  } else if (!list.items.length) {
    body = q ? (
      <EmptyState icon="solar:magnifer-linear" title="سرویسی با این نام پیدا نشد." />
    ) : (
      <EmptyState
        icon="solar:shield-check-linear"
        title="هنوز سرویسی ندارید."
        action={
          can("shop") ? (
            <ActionButton tone="accent" icon="solar:cart-large-2-linear" onPress={() => go("shop")}>
              خرید سرویس
            </ActionButton>
          ) : undefined
        }
      />
    );
  } else {
    body = (
      <>
        <ul className="flex flex-col" aria-label="فهرست سرویس‌ها">
          {list.items.map((service) => (
            <li key={service.id}>
              <ServiceListRow service={service} onOpen={openService} />
            </li>
          ))}
        </ul>
        {list.status === "error" ? <ErrorState message={list.error} /> : null}
        {list.next ? (
          <ActionButton tone="neutral" fullWidth isPending={list.status === "loading"} onPress={more}>
            سرویس‌های بیشتر
          </ActionButton>
        ) : null}
      </>
    );
  }

  return (
    <>
      <ScreenTitle title="سرویس‌ها" />
      <LatinSearchField aria-label="جست‌وجوی نام سرویس" value={text} onChange={setText} fullWidth>
        <SearchField.Group className="!h-12 gap-2 !ps-1.5">
          <SearchGlyph />
          {/* Empty, the field follows the page so the placeholder sits at the start (right); a typed name keeps its own direction. */}
          <SearchField.Input placeholder="نام سرویس را وارد کنید..." maxLength={SEARCH_MAX} dir={text ? "auto" : "rtl"} className="text-start" />
          <SearchClear />
        </SearchField.Group>
      </LatinSearchField>
      {/* The box fills the rest of the screen, empty or full; a long list scrolls inside it and «بیشتر» sits at its end. */}
      <section className="inset-tile flex min-h-0 flex-1 flex-col rounded-xl p-4" aria-label="سرویس‌های من">
        <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto pe-1">
          {/* Loading, error and empty states sit in the middle of the box. */}
          {list.items.length ? body : <div className="my-auto">{body}</div>}
        </div>
      </section>
    </>
  );
}
