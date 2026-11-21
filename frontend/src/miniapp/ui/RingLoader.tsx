import { useId } from "react";

type RingLoaderProps = {
  /** Outer size in px; the Figma ring (track 142px across, with room for its rim) is 152. */
  size?: number;
  /** The soft purple glow behind the ring; off for small inline uses. */
  glow?: boolean;
  className?: string;
};

// Measured on the Figma "Loading" frames (light and dark): a 14px track at radius 64, a quarter arc
// on it that fades from clear to purple, and a thin light rim drawn over the arc's capsule, set 2.75px
// further out, so the rim crosses the purple along the inner edge and rings the arc on the outside.
const VIEW = 152;
const CENTER = VIEW / 2;
const TRACK = 14;
const RADIUS = 64;
const RIM_RADIUS = RADIUS + 2.75;
const RIM_LINE = 1.5;

/** A quarter arc from 12 to 3 o'clock at radius `r`. */
function quarterArc(r: number): string {
  return `M ${CENTER} ${CENTER - r} A ${r} ${r} 0 0 1 ${CENTER + r} ${CENTER}`;
}

/**
 * Figma "Loading": a turning purple arc on a quiet track, outlined by a thin light rim, with a soft
 * glow behind. Decorative: the caller says what is loading (role="status" text or aria-busy).
 */
export function RingLoader({ size = VIEW, glow = true, className = "" }: RingLoaderProps) {
  const id = useId().replace(/:/g, "");
  const fade = `ring-fade-${id}`;
  const rimMask = `ring-rim-${id}`;
  const rim = quarterArc(RIM_RADIUS);
  return (
    <span aria-hidden className={`ring-loader relative inline-flex shrink-0 ${className}`} style={{ width: size, height: size }}>
      {glow ? <span className="ring-loader__glow pointer-events-none absolute -inset-1/2 rounded-full" /> : null}
      <svg viewBox={`0 0 ${VIEW} ${VIEW}`} className="relative size-full overflow-visible">
        <defs>
          {/* From the start cap (top) to the end cap (right): clear purple to full purple. */}
          <linearGradient id={fade} gradientUnits="userSpaceOnUse" x1={CENTER} y1={CENTER - RADIUS} x2={CENTER + RADIUS} y2={CENTER}>
            <stop offset="0%" stopColor="var(--ring-loader-arc)" stopOpacity={0.08} />
            <stop offset="100%" stopColor="var(--ring-loader-arc)" stopOpacity={1} />
          </linearGradient>
          {/* The rim is the outline of a capsule: a wide stroke with a narrower one cut out of it. */}
          <mask id={rimMask} maskUnits="userSpaceOnUse" x={0} y={0} width={VIEW} height={VIEW}>
            <path d={rim} fill="none" stroke="white" strokeWidth={TRACK + RIM_LINE} strokeLinecap="round" />
            <path d={rim} fill="none" stroke="black" strokeWidth={TRACK - RIM_LINE} strokeLinecap="round" />
          </mask>
        </defs>
        <circle cx={CENTER} cy={CENTER} r={RADIUS} fill="none" stroke="var(--ring-loader-track)" strokeWidth={TRACK} />
        <g className="ring-loader__arc">
          <path d={quarterArc(RADIUS)} fill="none" stroke={`url(#${fade})`} strokeWidth={TRACK} strokeLinecap="round" className="ring-loader__fill" />
          <path d={rim} fill="none" stroke="var(--ring-loader-rim)" strokeWidth={TRACK + RIM_LINE} strokeLinecap="round" mask={`url(#${rimMask})`} />
        </g>
      </svg>
    </span>
  );
}

/** A screen or section that is still loading: the ring, centred, with a short line under it. */
export function LoadingRing({ label = "در حال بارگذاری…", size = 96 }: { label?: string; size?: number }) {
  return (
    <div role="status" className="my-auto flex flex-col items-center gap-6 py-10 text-center">
      <RingLoader size={size} />
      <p className="text-sm text-muted">{label}</p>
    </div>
  );
}
