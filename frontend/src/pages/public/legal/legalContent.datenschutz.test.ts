/**
 * Datenschutzerklärung (Überarbeitung 2026-12-29) : beide Sprachen haben denselben Aufbau und nennen
 * die Verarbeitungen, die die App wirklich vornimmt.
 */
import { describe, expect, it } from "vitest";

import { DATENSCHUTZ } from "./legalContent";

const { de, fr } = DATENSCHUTZ;
const text = (l: "de" | "fr") =>
  DATENSCHUTZ[l].sections.flatMap((s) => [...(s.absaetze ?? []), ...(s.liste ?? [])]).join("\n");

describe("Datenschutzerklärung", () => {
  it("ist in beiden Sprachen gleich aufgebaut", () => {
    expect(fr.sections.map((s) => [s.absaetze?.length, s.liste?.length])).toEqual(
      de.sections.map((s) => [s.absaetze?.length, s.liste?.length]),
    );
    const nummern = (l: "de" | "fr") => text(l).match(/^3\.\d+/gm);
    expect(nummern("de")).toHaveLength(18);
    expect(nummern("fr")).toEqual(nummern("de"));
  });

  it.each(["Railway", "Brevo", "DeepL", "Telegram", "Giphy", "Google Maps", "PayPal"])(
    "nennt %s",
    (dienst) => {
      expect(text("de")).toContain(dienst);
      expect(text("fr")).toContain(dienst);
    },
  );
});
