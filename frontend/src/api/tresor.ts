/** Tresor (apps.tresor) : Vereinszugänge, im Browser verschlüsselt (utils/tresorKrypto). */
import type { Schluesselpaar } from "../utils/tresorKrypto";
import { apiClient } from "./client";

export const KATEGORIEN = [
  "email",
  "hosting",
  "domain",
  "zahlung",
  "dienst",
  "social",
  "app",
  "schluessel",
  "sonstiges",
] as const;
export type Kategorie = (typeof KATEGORIEN)[number];
export const FAKTOREN = ["unklar", "ja", "nein", "unmoeglich"] as const;

/** Nur das hier liegt entschlüsselt vor, und nur im Browser. */
export interface Inhalt {
  benutzername?: string;
  passwort?: string;
  adresse?: string;
  codes?: string;
  notizen?: string;
}

export interface Uebergabe {
  titel: string;
  kategorie: Kategorie;
  ablauf_am: string | null;
  verantwortlich: string;
  vertretung: string;
  zweiter_faktor: (typeof FAKTOREN)[number];
  uebergeben_am: string | null;
}
export interface Eintrag extends Uebergabe {
  id: string;
  revision: number;
  passwort_geaendert_am: string | null;
  geloescht_am: string | null;
  geaendert_am: string;
}
export type EintragMitInhalt = Eintrag & { inhalt: string };

export interface Status {
  eingerichtet: boolean;
  version: number;
  zugang:
    (Schluesselpaar & { id: string; freigeschaltet: boolean; tresor_schluessel: string }) | null;
  notfall: {
    schluessel: string;
    code_ort: string;
    code_geprueft_am: string;
    kopie_am: string | null;
    kopie_veraltet: boolean;
  } | null;
}

export interface Zugang {
  id: string;
  name: string;
  email: string;
  ich: boolean;
  freigeschaltet: boolean;
  ohne_recht: boolean;
  oeffentlicher_schluessel: string;
  beantragt_am: string;
  freigeschaltet_am: string | null;
  freigeschaltet_von: string | null;
}

export interface Alles {
  version: number;
  stand: string;
  notfall_schluessel: string;
  eintraege: EintragMitInhalt[];
  verlauf: { id: number; eintrag: string; inhalt: string }[];
}
export interface Notfall {
  notfall_schluessel: string;
  notfall_hash: string;
  code_ort: string;
}
export interface Rotation extends Notfall {
  version: number;
  entfernt: string | null;
  zugaenge: { id: string; tresor_schluessel: string }[];
  eintraege: { id: string; revision: number; inhalt: string }[];
  verlauf: { id: number; inhalt: string }[];
}
export interface Fassung {
  id: number;
  inhalt: string;
  bis: string;
  ersetzt_von: string | null;
}
export type EintragSchreiben = Uebergabe & {
  id: string;
  inhalt: string;
  version: number;
  passwort_neu: boolean;
  revision?: number;
};

const B = "/tresor";
const hole = async <T>(pfad: string) => (await apiClient.get<T>(`${B}/${pfad}`)).data;
const sende = async <T>(pfad: string, daten: object = {}) =>
  (await apiClient.post<T>(`${B}/${pfad}`, daten)).data;

export const getStatus = () => hole<Status>("status/");
export const einrichten = (d: Schluesselpaar & Notfall & { tresor_schluessel: string }) =>
  sende<void>("einrichten/", d);
export const beantragen = (d: Schluesselpaar) => sende<void>("zugang/", d);
export const passwortSpeichern = async (d: Schluesselpaar) => {
  await apiClient.put(`${B}/zugang/`, d);
};
export const getZugaenge = () => hole<Zugang[]>("zugaenge/");
export const freischalten = (z: Zugang, tresor_schluessel: string, version: number) =>
  sende<void>(`zugaenge/${z.id}/freischalten/`, {
    tresor_schluessel,
    version,
    oeffentlicher_schluessel: z.oeffentlicher_schluessel,
  });
export const ablehnen = async (id: string) => {
  await apiClient.delete(`${B}/zugaenge/${id}/`);
};
export const getBekannt = (id: string) => hole<Eintrag[]>(`zugaenge/${id}/bekannt/`);
export const getAlles = (zweck: "pruefung" | "notfallkopie" | "rotieren") =>
  hole<Alles>(`alles/?zweck=${zweck}`);
export const rotieren = (d: Rotation) => sende<{ version: number }>("rotieren/", d);
export const codeNachweisen = (nachweis: string) =>
  sende<{ notfall_schluessel: string; version: number }>("wiederherstellen/", { nachweis });
export const wiederherstellen = (
  d: Schluesselpaar & { nachweis: string; tresor_schluessel: string; version: number },
) => sende<void>("wiederherstellen/", d);
export const kopieGespeichert = (version: number, stand: string) =>
  sende<void>("notfall/", { version, stand });
export const codeOrtSpeichern = (code_ort: string) => sende<void>("notfall/", { code_ort });
export const getUebergabeliste = async (sprache: string) =>
  (await apiClient.get<Blob>(`${B}/uebergabe/`, { params: { sprache }, responseType: "blob" }))
    .data;
export const getEintraege = () => hole<Eintrag[]>("eintraege/");
export const getEintrag = (id: string) => hole<EintragMitInhalt>(`eintraege/${id}/`);
export const getVerlauf = (id: string) => hole<Fassung[]>(`eintraege/${id}/verlauf/`);
export const eintragSpeichern = async (d: EintragSchreiben) =>
  d.revision === undefined
    ? sende<Eintrag>("eintraege/", d)
    : (await apiClient.put<Eintrag>(`${B}/eintraege/${d.id}/`, d)).data;
export const eintragLoeschen = async (id: string) => {
  await apiClient.delete(`${B}/eintraege/${id}/`);
};
export const eintragZurueck = (id: string) => sende<void>(`eintraege/${id}/zurueckholen/`);
