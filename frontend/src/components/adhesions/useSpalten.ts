import { useLayoutEffect, useState, type RefObject } from "react";

/** Gleichmäßige Spaltenzahl : so viele wie nötig in einer Reihe, sonst möglichst volle Reihen
 * (4 Angebote werden 2 + 2 statt 3 + 1). */
export function spaltenFuer(anzahl: number, breite: number, minBreite: number, abstand: number) {
  const max = Math.max(1, Math.floor((breite + abstand) / (minBreite + abstand)));
  if (anzahl <= max) return Math.max(1, anzahl);
  return Math.ceil(anzahl / Math.ceil(anzahl / max));
}

/** Misst den Behälter und liefert die Spaltenzahl ; `null`, solange nicht gemessen werden kann. */
export function useSpalten(
  ref: RefObject<HTMLElement>,
  anzahl: number,
  minBreite: number,
  abstand: number,
): number | null {
  const [breite, setBreite] = useState<number | null>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const messen = () => setBreite(el.clientWidth);
    messen();
    const beobachter = new ResizeObserver(messen);
    beobachter.observe(el);
    return () => beobachter.disconnect();
  }, [ref]);
  return breite ? spaltenFuer(anzahl, breite, minBreite, abstand) : null;
}
