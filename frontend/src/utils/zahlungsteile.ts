/** Beträge rund um Teilzahlungen. */
export function euro(betrag: string | number): string {
  return `${Number(betrag).toFixed(2).replace(".", ",")} €`;
}

/** Offener Rest einer Zahlung nach den bisherigen Teilen. */
export function offenerRest(betrag: string | number, teilBezahlt?: string): number {
  return Math.max(Number(betrag) - Number(teilBezahlt ?? 0), 0);
}

/** „12,50“ oder „12.50“ → „12.50“ ; null, wenn es kein Betrag ist. */
export function betragLesen(eingabe: string): string | null {
  const wert = eingabe.trim().replace(",", ".");
  return /^\d+(\.\d{1,2})?$/.test(wert) ? wert : null;
}
