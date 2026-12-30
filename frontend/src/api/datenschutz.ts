/** Datenschutz (apps.datenschutz) : Löschanträge, Anonymisierung, gesperrtes Zahlungsarchiv. */
import { apiClient } from "./client";

export interface Person {
  membre: string | null;
  user: string | null;
  name: string;
  email: string;
  nummer: string;
  statut: string;
  anonym: boolean;
}

export interface Loeschvorgang {
  id: string;
  status: "beantragt" | "anonymisiert" | "abgelehnt" | "zurueckgezogen";
  person: Person | null;
  selbst_beantragt: boolean;
  grund: string;
  beantragt_am: string;
  frist: string;
  entschieden_am: string | null;
  ablehnungsgrund: string;
  /** Stellen, an denen Name oder E-Mail noch in Texten stehen (Modell → Anzahl). */
  restfunde: Record<string, number>;
  archiv_vorhanden: boolean;
  aufbewahren_bis: string | null;
}

export interface Vorschau {
  person: Person;
  hindernisse: string[];
  hinweise: { code: string; anzahl: number }[];
  aufbewahren_bis: string | null;
}

export interface Archiv {
  name: string;
  anschrift: string;
  bestellungen: { nummer: string; empfaenger: string; anschrift: string }[];
  eingaenge: { datum: string; text: string }[];
}

export interface MeinAntrag {
  offen: boolean;
  beantragt_am: string | null;
  frist: string | null;
}

const BASIS = "/datenschutz";
const ziel = (p: Person) => (p.membre ? { membre: p.membre } : { user: p.user });

export const getMeinAntrag = async () => (await apiClient.get<MeinAntrag>(`${BASIS}/mein/`)).data;
export const stelleAntrag = async (grund: string) =>
  (await apiClient.post<MeinAntrag>(`${BASIS}/mein/`, { grund })).data;
export const ziehAntragZurueck = async () =>
  (await apiClient.delete<MeinAntrag>(`${BASIS}/mein/`)).data;

export const getVorgaenge = async () =>
  (await apiClient.get<Loeschvorgang[]>(`${BASIS}/vorgaenge/`)).data;
export const getVorschlaege = async () =>
  (await apiClient.get<Person[]>(`${BASIS}/vorschlaege/`)).data;
export const suchePersonen = async (q: string) =>
  (await apiClient.get<Person[]>(`${BASIS}/personen/`, { params: { q } })).data;
export const getVorschau = async (p: Person) =>
  (await apiClient.get<Vorschau>(`${BASIS}/vorschau/`, { params: ziel(p) })).data;
export const anonymisiere = async (arg: { person: Person; grund: string; bestaetigung: string }) =>
  (
    await apiClient.post<Loeschvorgang>(`${BASIS}/anonymisieren/`, {
      ...ziel(arg.person),
      grund: arg.grund,
      bestaetigung: arg.bestaetigung,
    })
  ).data;
export const lehneAb = async (arg: { id: string; grund: string }) =>
  (await apiClient.post<Loeschvorgang>(`${BASIS}/vorgaenge/${arg.id}/ablehnen/`, arg)).data;
export const oeffneArchiv = async (arg: { id: string; grund: string }) =>
  (await apiClient.post<Archiv>(`${BASIS}/vorgaenge/${arg.id}/archiv/`, arg)).data;

/** Eigene Daten als ZIP ; verlangt das Passwort. */
export const ladeMeineDaten = async (passwort: string) =>
  (await apiClient.post<Blob>(`${BASIS}/mein/daten/`, { passwort }, { responseType: "blob" })).data;
/** Auskunft für eine andere Person (App-Administrator). */
export const ladeAuskunft = async (p: Person) =>
  (await apiClient.post<Blob>(`${BASIS}/auskunft/`, ziel(p), { responseType: "blob" })).data;
