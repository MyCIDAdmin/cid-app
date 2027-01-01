/** Datenschutz, Sperren und Anmeldung : jeder Text-Schlüssel existiert auf Deutsch und Französisch. */
import { describe, expect, it } from "vitest";

import aktivitaetDe from "../public/locales/de/aktivitaet.json";
import authDe from "../public/locales/de/auth.json";
import datenschutzDe from "../public/locales/de/datenschutz.json";
import tresorDe from "../public/locales/de/tresor.json";
import aktivitaetFr from "../public/locales/fr/aktivitaet.json";
import authFr from "../public/locales/fr/auth.json";
import datenschutzFr from "../public/locales/fr/datenschutz.json";
import tresorFr from "../public/locales/fr/tresor.json";

const QUELLEN = import.meta.glob(
  [
    "./components/datenschutz/*.tsx",
    "./components/tresor/*.tsx",
    "./pages/admin/AdminTresorPage.tsx",
    "./components/profil/DatenAbschnitt.tsx",
    "./pages/admin/AdminDatenschutzPage.tsx",
    "./components/aktivitaet/SperrenListe.tsx",
    "./pages/LoginPage.tsx",
  ],
  { query: "?raw", import: "default", eager: true },
) as Record<string, string>;

function schluessel(obj: object, vorsatz = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) =>
    v && typeof v === "object" ? schluessel(v, `${vorsatz}${k}.`) : [`${vorsatz}${k}`],
  );
}

describe("Übersetzungen Sicherheit und Datenschutz", () => {
  it.each([
    ["de", [aktivitaetDe, authDe, datenschutzDe, tresorDe]],
    ["fr", [aktivitaetFr, authFr, datenschutzFr, tresorFr]],
  ])("hat alle Schlüssel auf %s", (_sprache, dateien) => {
    const texte = dateien as object[];
    for (const [datei, text] of Object.entries(QUELLEN)) {
      const ns = /tresor/i.test(datei)
        ? 3
        : datei.includes("aktivitaet")
          ? 0
          : datei.includes("Login")
            ? 1
            : 2;
      const da = schluessel(texte[ns]);
      // Auch `t(x ? "a" : "b")` ; zusammengesetzte Schlüssel t(`gruppe.${x}`) : Gruppe prüfen.
      for (const m of text.matchAll(/\bt\(([^`]*?)[,)]/g)) {
        for (const k of m[1].matchAll(/"([a-z_0-9.]+)"/g))
          // Mehrzahl (`_one`/`_other`) und Listen zählen unter ihrem Grundnamen.
          expect(
            da.some((x) => x === k[1] || x === `${k[1]}_one` || x.startsWith(`${k[1]}.0`)),
            `${datei}: ${k[1]}`,
          ).toBe(true);
      }
      for (const m of text.matchAll(/\bt\(\s*`([a-z_0-9.]+)\.\$\{/g)) {
        expect(
          da.some((k) => k.startsWith(`${m[1]}.`)),
          `${datei}: ${m[1]}`,
        ).toBe(true);
      }
    }
  });

  it("hat in beiden Sprachen dieselben Schlüssel", () => {
    expect(schluessel(datenschutzFr).sort()).toEqual(schluessel(datenschutzDe).sort());
    expect(schluessel(tresorFr).sort()).toEqual(schluessel(tresorDe).sort());
    expect(schluessel(aktivitaetFr.sperren).sort()).toEqual(
      schluessel(aktivitaetDe.sperren).sort(),
    );
    expect(schluessel(authFr.login).sort()).toEqual(schluessel(authDe.login).sort());
  });
});
