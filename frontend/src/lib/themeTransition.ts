/**
 * The theme switch animation: the new theme is revealed as a circle growing from the toggle.
 *
 * Uses the View Transitions API where the browser has it (Chrome/Telegram Android, Safari 18+)
 * and switches instantly elsewhere or when the visitor asked for reduced motion.
 */

/** Set on <html> only while a theme reveal runs, so other view transitions keep their defaults. */
export const THEME_SWITCH_CLASS = "theme-switching";

const REVEAL_MS = 560;
const REVEAL_EASING = "cubic-bezier(0.22, 1, 0.36, 1)";

type Point = { x: number; y: number };

type ViewTransitionLike = { ready: Promise<void>; finished: Promise<void> };
type DocumentWithTransitions = Document & {
  startViewTransition?: (update: () => void) => ViewTransitionLike;
};

function prefersReducedMotion(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/** Distance from the origin to the farthest viewport corner: the circle must cover the screen. */
export function revealRadius(origin: Point, width: number, height: number): number {
  return Math.hypot(Math.max(origin.x, width - origin.x), Math.max(origin.y, height - origin.y));
}

/** Runs `update` (which repaints the page in the new theme) behind a circular reveal from `origin`. */
export function revealThemeChange(update: () => void, origin: Point | null): void {
  const doc = document as DocumentWithTransitions;
  if (!origin || typeof doc.startViewTransition !== "function" || prefersReducedMotion()) {
    update();
    return;
  }
  const root = doc.documentElement;
  root.classList.add(THEME_SWITCH_CLASS);
  const transition = doc.startViewTransition.call(doc, update);
  const radius = revealRadius(origin, window.innerWidth, window.innerHeight);
  transition.ready
    .then(() => {
      root.animate(
        {
          clipPath: [
            `circle(0px at ${origin.x}px ${origin.y}px)`,
            `circle(${radius}px at ${origin.x}px ${origin.y}px)`,
          ],
        },
        { duration: REVEAL_MS, easing: REVEAL_EASING, pseudoElement: "::view-transition-new(root)" },
      );
    })
    .catch(() => {
      // The browser skipped the transition (hidden tab, another one running): the theme still changed.
    });
  transition.finished
    .catch(() => undefined)
    .finally(() => root.classList.remove(THEME_SWITCH_CLASS));
}

/** Centre of an element in viewport coordinates, where the reveal starts. */
export function centreOf(element: Element | null): Point | null {
  if (!element) return null;
  const box = element.getBoundingClientRect();
  return { x: box.left + box.width / 2, y: box.top + box.height / 2 };
}
