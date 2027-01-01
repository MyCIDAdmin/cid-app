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

  // Rückmeldung eines Testers, 2027-01-01
  it("widerspricht sich bei Bankdaten und Logfiles nicht", () => {
    expect(text("de")).not.toMatch(/nach 7 Tagen anonymisiert|Kontodaten von Mitgliedern/);
    expect(text("fr")).not.toMatch(/anonymisée après 7 jours/);
    expect(text("de")).toContain("nicht Ihre IBAN");
    expect(text("fr")).toContain("pas votre IBAN");
  });

  it("schließt Fotos mit Kindern aus", () => {
    expect(text("de")).toContain("unter 18 Jahren zu erkennen sind, veröffentlichen wir nicht");
    expect(text("fr")).toContain("moins de 18 ans sont reconnaissables");
  });
});
