"use client";

import { useEffect, useState } from "react";

import type { TileTone } from "@/components/ui/IconTile";

import { api } from "../../core/api";

/** Telegram's own idea: a person without a photo gets one of seven colours, always the same for them. */
const AVATAR_TONES: readonly TileTone[] = ["red", "orange", "purple", "green", "teal", "blue", "pink"];
const PHOTO_PATH = "/api/mini/me/photo";

export function avatarTone(userId: number): TileTone {
  const id = Math.abs(Math.trunc(Number(userId) || 0));
  return AVATAR_TONES[id % AVATAR_TONES.length];
}

/** The first letter of the Telegram name (a whole character, also outside the basic plane), or "". */
export function avatarInitial(name: string): string {
  const first = Array.from(String(name || "").trim())[0] ?? "";
  return first.toLocaleUpperCase();
}

// One photo per visit: going back to the home screen shows it at once, without asking again.
let photoUrl: Promise<string | null> | null = null;

function loadPhoto(): Promise<string | null> {
  photoUrl ??= api<Blob>(PHOTO_PATH, { blob: true })
    .then((blob) => (blob instanceof Blob && blob.size && blob.type.startsWith("image/") ? URL.createObjectURL(blob) : null))
    .catch(() => null);
  return photoUrl;
}

/** Forget the loaded photo (tests). */
export function resetProfilePhoto(): void {
  photoUrl = null;
}

function useProfilePhoto(): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    void loadPhoto().then((next) => {
      if (alive) setUrl(next);
    });
    return () => {
      alive = false;
    };
  }, []);
  return url;
}

/**
 * The home screen's large round avatar: the person's Telegram profile photo (read by the server with the
 * shop's bot), and until it arrives, or when there is none, their initial on their own colour.
 */
export function ProfileAvatar({ userId, name }: { userId: number; name: string }) {
  const photo = useProfilePhoto();
  const initial = avatarInitial(name);
  return (
    <span
      aria-hidden
      className="relative flex aspect-square w-[min(100%,16rem)] items-center justify-center overflow-hidden rounded-full text-8xl font-bold text-white"
      style={{ backgroundColor: `var(--tile-${avatarTone(userId)})` }}
    >
      {initial}
      {photo ? <img src={photo} alt="" className="absolute inset-0 size-full object-cover" /> : null}
    </span>
  );
}
