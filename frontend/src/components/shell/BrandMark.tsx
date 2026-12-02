import { asset } from "@/lib/asset";

type BrandMarkProps = {
  /** A shop's own logo URL from the server (the light theme's); the ShieldRay shield otherwise. */
  logoUrl?: string | null;
  /** The logo for the dark theme; the light one is used in both themes when this is missing. */
  darkLogoUrl?: string | null;
  name?: string;
  showName?: boolean;
  size?: number;
};

/** A same-origin upload path: no scheme, no "//", no ".." segment, plain path characters only. */
const SAME_ORIGIN_PATH = /^\/(?!\/)(?!.*\.\.)[A-Za-z0-9_\-./]+$/;
const IMAGE_CLASS = "shrink-0 rounded-sm object-contain";

function safePath(url: string | null | undefined): string {
  return url && SAME_ORIGIN_PATH.test(url) ? url : "";
}

/**
 * The brand's logo and, optionally, its name. With two different logos both images are drawn and the
 * theme class on <html> picks one in CSS (`dark:hidden` / `hidden dark:block`), so the right logo shows
 * from the first paint with no script and no flash.
 */
export function BrandMark({ logoUrl, darkLogoUrl, name = "ShieldRay", showName = false, size = 32 }: BrandMarkProps) {
  const light = safePath(logoUrl) || asset("/brand/shieldray-logo.png");
  const dark = safePath(darkLogoUrl) || light;
  const label = showName ? "" : name;
  return (
    <span className="flex min-w-0 items-center gap-2.5">
      {dark === light ? (
        <img src={light} alt={label} width={size} height={size} className={IMAGE_CLASS} />
      ) : (
        <span role={label ? "img" : undefined} aria-label={label || undefined} className="flex shrink-0">
          <img src={light} alt="" aria-hidden="true" width={size} height={size} className={`${IMAGE_CLASS} dark:hidden`} />
          <img src={dark} alt="" aria-hidden="true" width={size} height={size} className={`${IMAGE_CLASS} hidden dark:block`} />
        </span>
      )}
      {showName ? <bdi className="truncate text-base font-semibold text-foreground">{name}</bdi> : null}
    </span>
  );
}
