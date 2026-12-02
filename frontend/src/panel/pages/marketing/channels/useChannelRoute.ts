"use client";

import { toast } from "@heroui/react";
import { useEffect, useMemo } from "react";

import { useLocation } from "@/lib/location";

import { takeFlash } from "../../../core/actions";
import { useUrlFlash } from "../../../core/data";
import { parseChannelRoute, type ChannelRoute } from "./channels";

/** The page address read as a channels route (null before the address is known, or for any other address). */
export function useChannelRoute(): ChannelRoute | null {
  const { path } = useLocation();
  return useMemo(() => parseChannelRoute(path), [path]);
}

/** A message left in the address (`?ok=`, `?err=`) or carried over from the page that posted: shown once. */
export function useChannelFlash(): void {
  useUrlFlash();
  useEffect(() => {
    const message = takeFlash();
    if (message) toast.success(message);
  }, []);
}
