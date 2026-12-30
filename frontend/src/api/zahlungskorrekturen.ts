/** Client API — Teilzahlungen und Korrekturen (backend/apps/cotisations/korrektur_views.py). */
import type {
  KorrekturFolge,
  KorrekturPayload,
  Teilzahlung,
  TeilzahlungPayload,
  Zahlungskorrektur,
  ZahlungsZiel,
} from "../types/zahlungskorrektur";
import { apiClient } from "./client";

const TEILE = "/cotisations/teilzahlungen/";
const KORREKTUREN = "/cotisations/korrekturen/";

export async function listTeilzahlungen(params: ZahlungsZiel): Promise<Teilzahlung[]> {
  return (await apiClient.get<Teilzahlung[]>(TEILE, { params })).data;
}

export async function erfasseTeilzahlung(payload: TeilzahlungPayload): Promise<Teilzahlung> {
  return (await apiClient.post<Teilzahlung>(TEILE, payload)).data;
}

export async function listKorrekturen(
  params: Partial<ZahlungsZiel> & { status?: "offen" },
): Promise<Zahlungskorrektur[]> {
  return (await apiClient.get<Zahlungskorrektur[]>(KORREKTUREN, { params })).data;
}

export async function korrekturVorschau(payload: KorrekturPayload): Promise<KorrekturFolge[]> {
  const { data } = await apiClient.post<{ folgen: KorrekturFolge[] }>(
    `${KORREKTUREN}vorschau/`,
    payload,
  );
  return data.folgen;
}

export async function beantrageKorrektur(payload: KorrekturPayload): Promise<Zahlungskorrektur> {
  return (await apiClient.post<Zahlungskorrektur>(KORREKTUREN, payload)).data;
}

export async function entscheideKorrektur(
  id: string,
  wahl: "genehmigen" | "ablehnen" | "zurueckziehen",
  grund = "",
): Promise<Zahlungskorrektur> {
  return (await apiClient.post<Zahlungskorrektur>(`${KORREKTUREN}${id}/${wahl}/`, { grund })).data;
}
