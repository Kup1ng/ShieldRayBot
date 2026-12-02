"use client";

import type { ReactNode } from "react";

import type { Loaded } from "./useLoad";
import { ErrorState, LoadingState } from "../../ui/ScreenState";

/** A sheet body that loads: the loading ring, error with retry, else the content. */
export function SheetLoad<T>({
  state,
  onRetry,
  compact = false,
  children,
}: {
  state: Loaded<T>;
  onRetry: () => void;
  compact?: boolean;
  children: (data: T) => ReactNode;
}) {
  if (state.status === "loading") return <LoadingState compact={compact} />;
  if (state.status === "error") return <ErrorState message={state.error} onRetry={onRetry} />;
  return <>{children(state.data)}</>;
}
