/**
 * Zahlungshinweise, Erinnerungsregeln, Zahlungsverbindungen : jeder verwendete Text-Schlüssel
 * existiert auf Deutsch und Französisch (sonst zeigt die App den technischen Namen).
 */
import { describe, expect, it } from "vitest";

import de from "../public/locales/de/cotisations.json";
import fr from "../public/locales/fr/cotisations.json";

const QUELLEN = import.meta.glob(
  [
    "./components/cotisations/{ErinnerungsRegeln,HinweisButton,QrBildFeld,ZahlungshinweisDialog}.tsx",
    "./pages/admin/ZahlungsverbindungPage.tsx",
    "./pages/cotisations/CotisationsEnAttentePage.tsx",
  ],
  { query: "?raw", import: "default", eager: true },
) as Record<string, string>;
const GRUPPEN = ["zahlungshinweis", "erinnerungsregeln", "zahlungsverbindung"] as const;

function flach(obj: object, vorsatz = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) =>
    v && typeof v === "object" ? flach(v, `${vorsatz}${k}.`) : [`${vorsatz}${k}`],
  );
}

describe("Texte der Zahlungshinweise", () => {
  const text = Object.values(QUELLEN).join("\n");
  const benutzt = [
    ...text.matchAll(/["`]((?:zahlungshinweis|erinnerungsregeln|zahlungsverbindung)\.[a-z_.]+)/g),
  ].map((m) => m[1]);

  it.each([
    ["de", de],
    ["fr", fr],
  ])("alle Schlüssel vorhanden (%s)", (_sprache, datei) => {
    const vorhanden = flach(datei);
    expect(benutzt.length).toBeGreaterThan(50);
    const fehlend = benutzt.filter((k) =>
      k.endsWith(".")
        ? !vorhanden.some((v) => v.startsWith(k))
        : !vorhanden.includes(k) && !vorhanden.includes(`${k}_other`),
    );
    expect(fehlend).toEqual([]);
  });

  it("Deutsch und Französisch haben dieselben Schlüssel", () => {
    for (const g of GRUPPEN) expect(flach(fr[g]).sort()).toEqual(flach(de[g]).sort());
  });
});
