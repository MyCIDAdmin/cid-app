import { apiClient } from "./client";
import type {
  EntwurfAntwort,
  ExportWahl,
  Knoten,
  KnotenPayload,
  MeinEintrag,
  Organigramm,
  OrgaPersonAdmin,
  OrgaStand,
  Sichtbarkeit,
  UeberUnsTexte,
} from "../types/verein";

export interface OrganigrammFilter {
  entwurf?: boolean;
  oeffentlich?: boolean;
}

const params = ({ entwurf, oeffentlich }: OrganigrammFilter) => ({
  entwurf: entwurf ? 1 : undefined,
  ansicht: oeffentlich ? "oeffentlich" : undefined,
});

export async function holeOrganigramm(filter: OrganigrammFilter): Promise<Organigramm> {
  const { data } = await apiClient.get<Organigramm>("/verein/organigramm/", {
    params: params(filter),
  });
  return data;
}

export async function exportiere(
  typ: ExportWahl,
  sprache: string,
  filter: OrganigrammFilter,
): Promise<Blob> {
  const { data } = await apiClient.get<Blob>("/verein/organigramm/export/", {
    params: { ...params(filter), typ, sprache },
    responseType: "blob",
  });
  return data;
}

export async function bewerben(
  id: string,
  payload: { nachricht: string; verfuegbarkeit: string },
): Promise<void> {
  await apiClient.post(`/verein/organigramm/${id}/bewerben/`, payload);
}

type EintragAntwort = { eintrag: MeinEintrag | null };

export async function holeMeinenEintrag(): Promise<MeinEintrag | null> {
  const { data } = await apiClient.get<EintragAntwort>("/verein/mein-eintrag/");
  return data.eintrag;
}

export async function entscheide(payload: {
  sichtbarkeit: Sichtbarkeit;
  mit_bild: boolean;
}): Promise<void> {
  await apiClient.patch("/verein/mein-eintrag/", payload);
}

function fotoForm(datei: File): FormData {
  const form = new FormData();
  form.append("foto", datei);
  return form;
}

/** `null` entfernt das Bild. */
export async function meinFoto(datei: File | null): Promise<void> {
  if (datei) await apiClient.post("/verein/mein-eintrag/", fotoForm(datei));
  else await apiClient.delete("/verein/mein-eintrag/");
}

export async function holeEntwurf(): Promise<EntwurfAntwort> {
  const { data } = await apiClient.get<EntwurfAntwort>("/verein/knoten/");
  return data;
}

export async function speichereKnoten(id: string | null, payload: KnotenPayload): Promise<Knoten> {
  const { data } = id
    ? await apiClient.patch<Knoten>(`/verein/knoten/${id}/`, payload)
    : await apiClient.post<Knoten>("/verein/knoten/", payload);
  return data;
}

export async function loescheKnoten(id: string): Promise<void> {
  await apiClient.delete(`/verein/knoten/${id}/`);
}

export async function verschiebeKnoten(id: string, richtung: "hoch" | "runter"): Promise<void> {
  await apiClient.post(`/verein/knoten/${id}/verschieben/`, { richtung });
}

export async function schreibeAus(
  id: string,
  payload: { oeffentlich: boolean; frist: string | null },
): Promise<Knoten> {
  const { data } = await apiClient.post<Knoten>(`/verein/knoten/${id}/ausschreiben/`, payload);
  return data;
}

export async function holePerson(
  wer: { membre: string } | { name: string },
): Promise<OrgaPersonAdmin> {
  const { data } = await apiClient.post<OrgaPersonAdmin>("/verein/personen/", wer);
  return data;
}

export async function bestaetigeZustimmung(
  id: string,
  zustimmung: boolean,
): Promise<OrgaPersonAdmin> {
  const { data } = await apiClient.patch<OrgaPersonAdmin>(`/verein/personen/${id}/`, {
    zustimmung,
  });
  return data;
}

export async function personFoto(id: string, datei: File | null): Promise<OrgaPersonAdmin> {
  const url = `/verein/personen/${id}/foto/`;
  const { data } = datei
    ? await apiClient.post<OrgaPersonAdmin>(url, fotoForm(datei))
    : await apiClient.delete<OrgaPersonAdmin>(url);
  return data;
}

export async function holeStaende(): Promise<OrgaStand[]> {
  const { data } = await apiClient.get<OrgaStand[]>("/verein/staende/");
  return data;
}

export async function veroeffentliche(notiz: string): Promise<void> {
  await apiClient.post("/verein/staende/", { notiz });
}

export async function stelleWiederHer(id: string): Promise<void> {
  await apiClient.post(`/verein/staende/${id}/wiederherstellen/`);
}

export async function bitteUmFreigabe(): Promise<{ empfaenger: number }> {
  const { data } = await apiClient.post<{ empfaenger: number }>("/verein/knoten/freigabe/");
  return data;
}

type TexteAntwort = { texte: UeberUnsTexte };

/** Nur geänderte Texte ; alles andere steht in public.json. */
export async function holeUeberUnsTexte(): Promise<UeberUnsTexte> {
  const { data } = await apiClient.get<TexteAntwort>("/verein/ueber-uns/");
  return data.texte;
}

/** `null` stellt den mitgelieferten Text wieder her. */
export async function speichereUeberUnsTexte(
  texte: Record<string, { de: string; fr: string } | null>,
): Promise<UeberUnsTexte> {
  const { data } = await apiClient.put<TexteAntwort>("/verein/ueber-uns/", { texte });
  return data.texte;
}

/**
 * Mitgelieferte Texte in beiden Sprachen, direkt aus den Sprachdateien : i18next lädt nur die
 * gewählte Sprache sicher und liefert sonst den Schlüsselnamen. Fehlt ein Text, bricht das Laden ab,
 * damit nie ein Schlüsselname als Text gespeichert wird.
 */
export async function holeUeberUnsVorgabe(felder: string[]): Promise<UeberUnsTexte> {
  const [de, fr] = await Promise.all(
    ["de", "fr"].map(async (sprache) => {
      const antwort = await fetch(`/locales/${sprache}/public.json`);
      if (!antwort.ok) throw new Error(`public.json ${sprache}`);
      return ((await antwort.json()) as { apropos: Record<string, string> }).apropos;
    }),
  );
  return Object.fromEntries(
    felder.map((f) => {
      if (!de[f] || !fr[f]) throw new Error(`Text fehlt : ${f}`);
      return [f, { de: de[f], fr: fr[f] }];
    }),
  );
}
