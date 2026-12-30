/**
 * Inhalte fremder Anbieter (Google Maps, GIPHY) erst nach einem Klick laden (30.12.2026) : vorher
 * erfährt der Anbieter nichts, auch keine IP-Adresse. Die Zustimmung gilt je Anbieter bis zum
 * Schließen oder Neuladen der App und wird nirgends gespeichert.
 */
import { useSyncExternalStore } from "react";

export type Anbieter = "google" | "giphy";

const erlaubt = new Set<Anbieter>();
const hoerer = new Set<() => void>();

function abonniere(h: () => void) {
  hoerer.add(h);
  return () => hoerer.delete(h);
}

export function erlaubeFremdinhalt(anbieter: Anbieter) {
  erlaubt.add(anbieter);
  hoerer.forEach((h) => h());
}

/** Nur für Tests : alle Zustimmungen zurücknehmen. */
export function vergissFremdinhalte() {
  erlaubt.clear();
  hoerer.forEach((h) => h());
}

export function useFremdinhalt(anbieter: Anbieter): boolean {
  return useSyncExternalStore(abonniere, () => erlaubt.has(anbieter));
}
