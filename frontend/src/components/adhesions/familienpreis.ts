/** Preis-Vorschau für ein Familienpaket (R35): Summe der zugewiesenen Angebote minus
 * Familienrabatt in %. Nur eine Anzeige – der gespeicherte Preis wird immer vom Server berechnet. */
import type { Beziehung, CampagneAdhesion, OffreAdhesion } from "../../types/adhesion";

/** Ab dieser Obergrenze gilt ein Angebot nicht mehr als Kinderangebot. */
export const KIND_MAX_ALTER = 18;

export type PaketRolle = "haupt" | "erwachsener" | "kind";

export interface PaketPosition {
  rolle: PaketRolle;
  angebot: OffreAdhesion;
  liste: number;
  anteil: number;
}

export interface PaketPreis {
  positionen: PaketPosition[];
  liste: number;
  gesamt: number;
  rabattPct: number;
}

const runden = (n: number) => Math.round((n + Number.EPSILON) * 100) / 100;

const vorauswahl = (offre: OffreAdhesion, rolle: PaketRolle): string | null => {
  if (rolle === "kind") return offre.familie_angebot_kinder;
  if (rolle === "erwachsener") return offre.familie_angebot_erwachsene;
  return offre.familie_angebot_hauptperson ?? offre.familie_angebot_erwachsene;
};

/** Angebote, die das Mitglied für diese Person wählen kann (dieselben Regeln prüft der Server) :
 * freigegeben, passend zum Alter ; die Vorauswahl des Pakets ist immer dabei. */
export function waehlbareAngebote(
  offre: OffreAdhesion,
  campagne: CampagneAdhesion,
  rolle: PaketRolle,
  geburtsjahr = "",
): OffreAdhesion[] {
  const vorgabe = vorauswahl(offre, rolle);
  return campagne.offres
    .filter((a) => {
      if (a.ist_familienpaket) return false;
      if (a.id === vorgabe) return true;
      if (a.familie_waehlbar === false || a.visible === false) return false;
      const min = a.condition_age_min ?? 0;
      const max = a.condition_age_max ?? Infinity;
      if (rolle !== "kind") return max > KIND_MAX_ALTER;
      if (!/^\d{4}$/.test(geburtsjahr.trim())) return min <= campagne.familie_max_alter_kind;
      const alter = campagne.annee - Number(geburtsjahr);
      return alter >= min && alter <= max;
    })
    .sort((a, b) => Number(a.prix_plein) - Number(b.prix_plein));
}

/** Die Wahl, sofern sie (noch) möglich ist, sonst die Vorauswahl. */
function wirksam(
  offre: OffreAdhesion,
  campagne: CampagneAdhesion,
  rolle: PaketRolle,
  wahl?: string,
  geburtsjahr?: string,
): string {
  const moeglich = waehlbareAngebote(offre, campagne, rolle, geburtsjahr);
  return moeglich.some((a) => a.id === wahl) ? (wahl as string) : (vorauswahl(offre, rolle) ?? "");
}

export interface PaketWahl {
  haupt: string;
  erwachsene: string[];
  kinder: string[];
}

/** Angebot je Person, wie es berechnet und gesendet wird. */
export function paketWahl(
  offre: OffreAdhesion,
  campagne: CampagneAdhesion,
  f: FamilienEingabe,
): PaketWahl {
  return {
    haupt: wirksam(offre, campagne, "haupt", f.hauptAngebot),
    erwachsene: f.erwachsene.map((e) => wirksam(offre, campagne, "erwachsener", e.angebot)),
    kinder: f.kinder.map((k) => wirksam(offre, campagne, "kind", k.angebot, k.geburtsjahr)),
  };
}

/** Anzahl (dann gilt die Vorauswahl) oder die Wahl je Person. `null`, wenn dem Paket (noch) keine
 * Angebote zugewiesen sind. */
export function berechnePaket(
  offre: OffreAdhesion,
  angebote: OffreAdhesion[],
  erwachsene: number | string[],
  kinder: number | string[],
  hauptWahl?: string,
): PaketPreis | null {
  const finde = (id: string | null) => (id ? angebote.find((a) => a.id === id) : undefined);
  const liste = (rolle: PaketRolle, wert: number | string[]) =>
    (typeof wert === "number" ? Array(wert).fill(vorauswahl(offre, rolle)) : wert).map(
      (id: string | null): [PaketRolle, OffreAdhesion | undefined] => [rolle, finde(id)],
    );
  const reihe = [
    ...liste("haupt", [hauptWahl || (vorauswahl(offre, "haupt") ?? "")]),
    ...liste("erwachsener", erwachsene),
    ...liste("kind", kinder),
  ];
  if (!reihe.every((r): r is [PaketRolle, OffreAdhesion] => r[1] !== undefined)) return null;
  const rabattPct = Number(offre.familie_rabatt_pct);
  const faktor = 1 - rabattPct / 100;
  const positionen = reihe.map(([rolle, angebot]) => ({
    rolle,
    angebot,
    liste: Number(angebot.prix_plein),
    anteil: runden(Number(angebot.prix_plein) * faktor),
  }));
  return {
    positionen,
    liste: runden(positionen.reduce((s, p) => s + p.liste, 0)),
    gesamt: runden(positionen.reduce((s, p) => s + p.anteil, 0)),
    rabattPct,
  };
}

export function formatEuro(betrag: string | number): string {
  return `${Number(betrag).toFixed(2).replace(".", ",")} €`;
}

export interface ErwachsenerEingabe {
  vorname: string;
  nachname: string;
  email: string;
  beziehung: Beziehung | "";
  angebot?: string;
}

export interface KindEingabe {
  vorname: string;
  nachname: string;
  geburtsjahr: string;
  beziehung: Beziehung;
  angebot?: string;
}

export interface FamilienEingabe {
  /** Gewähltes Angebot der Hauptperson ; leer = Vorauswahl des Pakets. */
  hauptAngebot?: string;
  erwachsene: ErwachsenerEingabe[];
  kinder: KindEingabe[];
  einwilligung: boolean;
}

export const LEERE_FAMILIE: FamilienEingabe = { erwachsene: [], kinder: [], einwilligung: false };

export function familieVollstaendig(f: FamilienEingabe): boolean {
  const gefuellt = (s: string) => s.trim().length > 0;
  const erwOk = f.erwachsene.every(
    (e) =>
      gefuellt(e.vorname) &&
      gefuellt(e.nachname) &&
      /^\S+@\S+\.\S+$/.test(e.email.trim()) &&
      e.beziehung,
  );
  const kinderOk = f.kinder.every(
    (k) => gefuellt(k.vorname) && gefuellt(k.nachname) && /^\d{4}$/.test(k.geburtsjahr.trim()),
  );
  const mindestensEine = f.erwachsene.length + f.kinder.length > 0;
  return mindestensEine && erwOk && kinderOk && (f.kinder.length === 0 || f.einwilligung);
}
