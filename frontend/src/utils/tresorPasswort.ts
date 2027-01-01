/** Passwort-Generator und Prüfung des Tresors. */
import type { Eintrag, Inhalt } from "../api/tresor";

const GRUPPEN = ["ABCDEFGHJKLMNPQRSTUVWXYZ", "abcdefghijkmnopqrstuvwxyz", "23456789"];
const SONDER = "!#$%&*+-=?@_";

/** Gleichverteilte Zufallszahl unter `n` (ohne Modulo-Verzerrung). */
function zahl(n: number) {
  const grenze = 2 ** 32 - (2 ** 32 % n);
  const x = new Uint32Array(1);
  do crypto.getRandomValues(x);
  while (x[0] >= grenze);
  return x[0] % n;
}

/** Jede Zeichenart kommt mindestens einmal vor. */
export function generieren(laenge: number, sonderzeichen: boolean) {
  const gruppen = sonderzeichen ? [...GRUPPEN, SONDER] : GRUPPEN;
  const alle = gruppen.join("");
  for (;;) {
    const p = Array.from({ length: laenge }, () => alle[zahl(alle.length)]).join("");
    if (gruppen.every((g) => [...p].some((z) => g.includes(z)))) return p;
  }
}

const HAEUFIG =
  /passwor|qwert|azert|1234|abcd|admin|willkommen|bienvenue|clubist|africain|mycid|tunis|0000/i;

/** Grobe Schätzung : Länge und Zeichenvielfalt, Abzug für häufige Muster und Wiederholungen. */
export function istSchwach(passwort: string, mindest = 12) {
  const arten = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((r) => r.test(passwort)).length;
  const verschieden = new Set(passwort).size;
  const passphrase = passwort.length >= 20 && verschieden >= 10;
  return (
    passwort.length < mindest ||
    verschieden < 8 ||
    (!passphrase && (arten < 3 || HAEUFIG.test(passwort)))
  );
}

export type Mangel = "schwach" | "doppelt" | "alt";
const JAHR = 365 * 86_400_000;

export function pruefen(liste: { eintrag: Eintrag; inhalt: Inhalt }[], jetzt = Date.now()) {
  const anzahl = new Map<string, number>();
  for (const { inhalt } of liste)
    if (inhalt.passwort) anzahl.set(inhalt.passwort, (anzahl.get(inhalt.passwort) ?? 0) + 1);
  return liste
    .map(({ eintrag, inhalt }) => {
      const maengel: Mangel[] = [];
      if (inhalt.passwort) {
        // Technische Schlüssel werden nicht nach Alter bewertet : ein Wechsel kann Daten kosten.
        if (istSchwach(inhalt.passwort)) maengel.push("schwach");
        if (anzahl.get(inhalt.passwort)! > 1) maengel.push("doppelt");
        const am = eintrag.passwort_geaendert_am;
        if (eintrag.kategorie !== "schluessel" && am && jetzt - Date.parse(am) > JAHR)
          maengel.push("alt");
      }
      return { eintrag, maengel };
    })
    .filter((x) => x.maengel.length > 0);
}

/** Was für die Übergabe noch fehlt. */
export type Offen = "verantwortlich" | "vertretung" | "faktor" | "passwort" | "wechsel";
export function uebergabeOffen(e: Eintrag): Offen[] {
  const offen: Offen[] = [];
  if (!e.verantwortlich) offen.push("verantwortlich");
  if (!e.vertretung) offen.push("vertretung");
  if (
    e.kategorie !== "schluessel" &&
    (e.zweiter_faktor === "nein" || e.zweiter_faktor === "unklar")
  )
    offen.push("faktor");
  if (!e.passwort_geaendert_am) offen.push("passwort");
  else if (
    e.kategorie !== "schluessel" &&
    e.uebergeben_am &&
    e.passwort_geaendert_am.slice(0, 10) < e.uebergeben_am
  )
    offen.push("wechsel");
  return offen;
}
