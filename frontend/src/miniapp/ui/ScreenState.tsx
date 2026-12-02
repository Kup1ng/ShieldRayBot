"use client";

import type { ReactNode } from "react";

import { Icon } from "@/icons/Icon";

import type { Resource } from "../types";
import { ActionButton } from "./ActionButton";
import { LoadingRing, RingLoader } from "./RingLoader";

const LOADING_TEXT = "در حال بارگذاری…";

/**
 * Something is still loading: the Figma ring with a short line under it, centred in the space it
 * has. `compact` is the small ring alone, for a row inside a card or a sheet.
 */
export function LoadingState({ compact = false, label = LOADING_TEXT }: { compact?: boolean; label?: string }) {
  if (!compact) return <LoadingRing label={label} />;
  return (
    <div role="status" className="flex justify-center py-4">
      <RingLoader size={40} glow={false} />
      <span className="sr-only">{label}</span>
    </div>
  );
}

export function ErrorState({ message, onRetry, retryLabel = "تلاش دوباره" }: { message: string; onRetry?: () => void; retryLabel?: string }) {
  return (
    <div className="flex flex-col items-center gap-4 py-8 text-center" role="alert">
      <span className="inline-flex size-14 items-center justify-center rounded-full bg-danger/10 text-danger">
        <Icon name="solar:danger-triangle-bold" size={28} />
      </span>
      <p className="max-w-xs text-sm leading-6 text-foreground/80">{message}</p>
      {onRetry ? (
        <ActionButton tone="neutral" icon="solar:refresh-linear" onPress={onRetry}>
          {retryLabel}
        </ActionButton>
      ) : null}
    </div>
  );
}

export function EmptyState({ icon = "solar:box-linear", title, action }: { icon?: string; title: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-4 py-8 text-center">
      <span className="inline-flex size-14 items-center justify-center rounded-full bg-accent-soft text-accent">
        <Icon name={icon} size={28} />
      </span>
      <p className="text-sm text-muted">{title}</p>
      {action}
    </div>
  );
}

/** Render a resource: the loading ring while loading, error with retry, else `children(data)`. */
export function Settled<T>({
  resource,
  compact = false,
  onRetry,
  children,
}: {
  resource: Resource<T>;
  compact?: boolean;
  onRetry?: () => void;
  children: (data: T) => ReactNode;
}) {
  if (resource.status === "loading") return <LoadingState compact={compact} />;
  if (resource.status === "error") return <ErrorState message={resource.error} onRetry={onRetry} />;
  return <>{children(resource.data)}</>;
}
