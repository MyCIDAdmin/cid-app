// @vitest-environment node
import { describe, expect, it } from "vitest";

import * as k from "./tresorKrypto";
import { generieren, istSchwach, pruefen, uebergabeOffen } from "./tresorPasswort";
import type { Eintrag } from "../api/tresor";

const E = (extra: Partial<Eintrag> = {}): Eintrag => ({
  id: "1",
  titel: "Railway",
  kategorie: "hosting",
  revision: 1,
  passwort_geaendert_am: "2027-01-10T10:00:00Z",
  ablauf_am: null,
  verantwortlich: "A",
  vertretung: "B",
  zweiter_faktor: "ja",
  uebergeben_am: null,
  geloescht_am: null,
  geaendert_am: "2027-01-10T10:00:00Z",
  ...extra,
});

describe("tresorKrypto", () => {
  it("öffnet nur mit dem richtigen Passwort und passt zum Format des Servers", async () => {
    const schluessel = await k.neuerTresorschluessel();
    const paar = await k.neuesSchluesselpaar("Grüner Löwe springt 7x");
    expect(paar.oeffentlicher_schluessel).toMatch(/^[A-Za-z0-9_-]{512}$/);
    expect(paar.privater_schluessel).toMatch(
      /^v1\.pbkdf2\.\d{6,7}\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{16}\.[A-Za-z0-9_-]+$/,
    );
    const verpackt = await k.fuerPerson(schluessel, paar.oeffentlicher_schluessel);
    expect(verpackt).toMatch(/^v1\.rsa\.[A-Za-z0-9_-]{512}$/);
    const text = await k.eintragVerschluesseln(schluessel, "id-1", { passwort: "geheim ü" });
    expect(text).toMatch(/^v1\.[A-Za-z0-9_-]{16}\.[A-Za-z0-9_-]{22,}$/);

    const offen = await k.oeffnen(paar.privater_schluessel, verpackt, "Grüner Löwe springt 7x");
    expect(await k.eintragEntschluesseln(offen, "id-1", text)).toEqual({ passwort: "geheim ü" });
    await expect(k.eintragEntschluesseln(offen, "id-2", text)).rejects.toThrow();
    await expect(k.oeffnen(paar.privater_schluessel, verpackt, "falsch")).rejects.toThrow();

    const neu = await k.passwortWechseln(paar.privater_schluessel, "Grüner Löwe springt 7x", "b");
    await expect(k.oeffnen(neu, verpackt, "Grüner Löwe springt 7x")).rejects.toThrow();
    await k.oeffnen(neu, verpackt, "b");
  }, 60_000);

  it("öffnet mit dem Code, auch in Kleinschreibung und ohne Striche", async () => {
    const schluessel = await k.neuerTresorschluessel();
    const code = k.neuerCode();
    expect(k.codeVollstaendig(code)).toBe(true);
    const n = await k.mitCodeVerpacken(schluessel, code);
    const hash = await crypto.subtle.digest(
      "SHA-256",
      Uint8Array.from((await k.nachweis(code)).match(/../g)!, (x) => parseInt(x, 16)),
    );
    // So prüft der Server den Nachweis.
    expect(n.notfall_hash).toBe(
      [...new Uint8Array(hash)].map((x) => x.toString(16).padStart(2, "0")).join(""),
    );
    const text = await k.eintragVerschluesseln(schluessel, "x", { a: 1 });
    const offen = await k.mitCodeOeffnen(
      n.notfall_schluessel,
      code.toLowerCase().replace(/-/g, " "),
    );
    expect(await k.eintragEntschluesseln(offen, "x", text)).toEqual({ a: 1 });
    await expect(k.mitCodeOeffnen(n.notfall_schluessel, k.neuerCode())).rejects.toThrow();
  });
});

describe("tresorPasswort", () => {
  it("erzeugt starke Passwörter und erkennt schwache", () => {
    for (let i = 0; i < 50; i++) expect(istSchwach(generieren(20, i % 2 === 0))).toBe(false);
    for (const p of ["Kurz1!", "Passwort2027!", "aaaaaaaaaaaaaaaa", "MyCID-2027-Admin"])
      expect(istSchwach(p), p).toBe(true);
    expect(istSchwach("vier zufaellige worte reichen hier")).toBe(false);
  });

  it("findet doppelte und alte Passwörter", () => {
    const p = "zK7#mQ2x!vB9wLp4";
    const funde = pruefen(
      [
        { eintrag: E(), inhalt: { passwort: p } },
        { eintrag: E({ passwort_geaendert_am: "2025-01-01T00:00:00Z" }), inhalt: { passwort: p } },
        { eintrag: E(), inhalt: {} },
      ],
      Date.parse("2027-02-01"),
    );
    expect(funde.map((f) => f.maengel)).toEqual([["doppelt"], ["doppelt", "alt"]]);
  });

  it("nennt offene Punkte der Übergabe", () => {
    expect(uebergabeOffen(E())).toEqual([]);
    expect(uebergabeOffen(E({ uebergeben_am: "2027-01-12" }))).toEqual(["wechsel"]);
    expect(
      uebergabeOffen(E({ vertretung: "", zweiter_faktor: "unklar", passwort_geaendert_am: null })),
    ).toEqual(["vertretung", "faktor", "passwort"]);
    expect(
      uebergabeOffen(
        E({ kategorie: "schluessel", zweiter_faktor: "unklar", uebergeben_am: "2027-02-01" }),
      ),
    ).toEqual([]);
  });
});
