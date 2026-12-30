/** Organigramm des Vereins (apps.verein). */

export type KnotenArt = "bereich" | "amt" | "frei";
export type Ausschreibung = "keine" | "initiativ" | "gesuch";
export type Sichtbarkeit = "offen" | "oeffentlich" | "intern" | "keine";
export type ExportWahl = "pdf" | "png";

export interface OrgaPerson {
  id: string;
  name: string;
  foto: string | null;
  /** Mitglieds-ID für den Chat ; null = kein Kontakt möglich. */
  kontakt: string | null;
}

/** Kästchen, wie es der Betrachter sehen darf. */
export interface OrgaKnoten {
  id: string;
  parent: string | null;
  art: KnotenArt;
  titel_de: string;
  titel_fr: string;
  aufgaben_de: string[];
  aufgaben_fr: string[];
  ausschreibung: Ausschreibung;
  besetzt: boolean;
  /** null trotz `besetzt` : Die Person hat ihren Namen nicht freigegeben. */
  person: OrgaPerson | null;
  vertretung: OrgaPerson | null;
  amtszeit_von: string | null;
  amtszeit_bis: string | null;
  stelle: { id: string; titel: string; frist: string | null } | null;
}

export interface Organigramm {
  stand: string | null;
  oeffentlich: boolean;
  kann_bewerben: boolean;
  knoten: OrgaKnoten[];
}

export interface OrgaPersonAdmin {
  id: string;
  membre: string | null;
  name: string;
  foto: string | null;
  sichtbarkeit: Sichtbarkeit;
  mit_bild: boolean;
  entschieden_am: string | null;
  angefragt_am: string | null;
  aktiv: boolean;
}

export interface MeinEintrag extends OrgaPersonAdmin {
  aemter: { titel_de: string; titel_fr: string; vertretung: boolean }[];
}

/** Kästchen im Entwurf (Verwaltung). */
export interface Knoten {
  id: string;
  parent: string | null;
  reihenfolge: number;
  art: KnotenArt;
  titel_de: string;
  titel_fr: string;
  aufgaben_de: string[];
  aufgaben_fr: string[];
  person: string | null;
  person_detail: OrgaPersonAdmin | null;
  vertretung: string | null;
  vertretung_detail: OrgaPersonAdmin | null;
  amtszeit_von: string | null;
  amtszeit_bis: string | null;
  ausschreibung: Ausschreibung;
  stelle: string | null;
  stelle_status: string | null;
  angenommen: { membre: string; name: string }[];
}

export type KnotenPayload = Partial<
  Pick<
    Knoten,
    | "parent"
    | "art"
    | "titel_de"
    | "titel_fr"
    | "aufgaben_de"
    | "aufgaben_fr"
    | "person"
    | "vertretung"
    | "amtszeit_von"
    | "amtszeit_bis"
    | "ausschreibung"
  >
>;

export interface OrgaStand {
  id: string;
  nummer: number;
  notiz: string;
  veroeffentlicht_am: string;
  von: string;
  anzahl: number;
}

export interface EntwurfAntwort {
  knoten: Knoten[];
  geaendert: boolean;
  stand: OrgaStand | null;
}

/** Geänderte Texte der Seite „Über uns“, je Schlüssel von `apropos` in public.json. */
export type UeberUnsTexte = Record<string, { de: string; fr: string }>;
