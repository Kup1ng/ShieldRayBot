/**
 * A screen's one accessible title. It is not drawn: the screen's own content already shows where
 * the visitor is, so a visible «icon + name» label would only repeat it.
 */
export function ScreenTitle({ title, as: Heading = "h1" }: { title: string; as?: "h1" | "h2" }) {
  return <Heading className="sr-only">{title}</Heading>;
}
