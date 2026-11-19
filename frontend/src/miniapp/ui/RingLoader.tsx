import { useId } from "react";

type RingLoaderProps = {
  /** Outer size in px; the Figma ring is 144. */
  size?: number;
  /** The soft purple glow behind the ring; off for small inline uses. */
  glow?: boolean;
  className?: string;
};

// Proportions of the Figma "Loading" ring: a thick track and a quarter arc with a light rim.
const VIEW = 144;
const TRACK = 14;
const RADIUS = (VIEW - TRACK) / 2 - 2;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;
const ARC = CIRCUMFERENCE / 4;

/**
 * Figma "Loading": a turning purple arc on a quiet track, with a light rim around the arc and a
 * soft glow behind. Decorative: the caller says what is loading (role="status" text or aria-busy).
 */
export function RingLoader({ size = VIEW, glow = true, className = "" }: RingLoaderProps) {
  const gradient = `ring-${useId().replace(/:/g, "")}`;
  return (
    <span aria-hidden className={`ring-loader relative inline-flex shrink-0 ${className}`} style={{ width: size, height: size }}>
      {glow ? <span className="ring-loader__glow pointer-events-none absolute -inset-1/2 rounded-full" /> : null}
      <svg viewBox={`0 0 ${VIEW} ${VIEW}`} className="relative size-full">
        <defs>
          <linearGradient id={gradient} x1="50%" y1="0%" x2="100%" y2="60%">
            <stop offset="0%" stopColor="var(--ring-loader-from)" />
            <stop offset="100%" stopColor="var(--ring-loader-to)" />
          </linearGradient>
        </defs>
        <circle cx={VIEW / 2} cy={VIEW / 2} r={RADIUS} fill="none" stroke="var(--ring-loader-track)" strokeWidth={TRACK} />
        <g className="ring-loader__arc">
          <circle
            cx={VIEW / 2}
            cy={VIEW / 2}
            r={RADIUS}
            fill="none"
            stroke="var(--ring-loader-rim)"
            strokeWidth={TRACK + 2}
            strokeLinecap="round"
            strokeDasharray={`${ARC} ${CIRCUMFERENCE}`}
            transform={`rotate(-90 ${VIEW / 2} ${VIEW / 2})`}
          />
          <circle
            cx={VIEW / 2}
            cy={VIEW / 2}
            r={RADIUS}
            fill="none"
            stroke={`url(#${gradient})`}
            strokeWidth={TRACK - 1}
            strokeLinecap="round"
            strokeDasharray={`${ARC} ${CIRCUMFERENCE}`}
            transform={`rotate(-90 ${VIEW / 2} ${VIEW / 2})`}
          />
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
