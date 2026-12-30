/** Organigramm : jeder fest eingetragene Text-Schlüssel existiert in Deutsch und Französisch. */
import { describe, expect, it } from "vitest";

import de from "../public/locales/de/verein.json";
import fr from "../public/locales/fr/verein.json";

const QUELLEN = import.meta.glob(
  [
    "./components/verein/*.tsx",
    "./pages/verein/*.tsx",
    "./pages/admin/AdminOrganigrammPage.tsx",
    "./pages/admin/AdminUeberUnsPage.tsx",
    "!./**/*.test.tsx",
  ],
  { query: "?raw", import: "default", eager: true },
) as Record<string, string>;

function schluessel(obj: Record<string, unknown>, vorsatz = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) =>
    v && typeof v === "object"
      ? schluessel(v as Record<string, unknown>, `${vorsatz}${k}.`)
      : [`${vorsatz}${k}`],
  );
}

function fehlende(sprache: Record<string, unknown>): string[] {
  const vorhanden = new Set(schluessel(sprache));
  const gibt = (k: string) =>
    vorhanden.has(k) || vorhanden.has(`${k}_one`) || vorhanden.has(`${k}_other`);
  const fehlend: string[] = [];
  for (const [datei, text] of Object.entries(QUELLEN)) {
    for (const m of text.matchAll(/\bt\(\s*"([a-z_0-9.]+)"/g)) {
      if (!gibt(m[1])) fehlend.push(`${datei}: ${m[1]}`);
    }
    // Zusammengesetzte Schlüssel wie t(`hilfe.ansicht.${wert}`) : die Gruppe muss existieren.
    for (const m of text.matchAll(/\bt\(\s*`([a-z_0-9.]+)\.\$\{/g)) {
      if (![...vorhanden].some((k) => k.startsWith(`${m[1]}.`))) {
        fehlend.push(`${datei}: ${m[1]}.*`);
      }
    }
  }
  return fehlend;
}

describe("Übersetzungen Organigramm", () => {
  it("findet die Quelldateien", () => {
    expect(Object.keys(QUELLEN).length).toBeGreaterThan(5);
  });

  it("jeder Schlüssel ist auf Deutsch vorhanden", () => {
    expect(fehlende(de)).toEqual([]);
  });

  it("jeder Schlüssel ist auf Französisch vorhanden", () => {
    expect(fehlende(fr)).toEqual([]);
  });

  it("beide Sprachen haben dieselben Schlüssel", () => {
    expect(schluessel(fr).sort()).toEqual(schluessel(de).sort());
  });
});
