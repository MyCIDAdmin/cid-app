/** Client API — Zahlungshinweise (backend/apps/cotisations/zahlungshinweis_views.py). */
import { apiClient } from "./client";
import type {
  ErinnerungsArt,
  ErinnerungsRegel,
  ErinnerungsRegelPatch,
  HinweisErgebnis,
  HinweisQuelle,
  HinweisSendenPayload,
  PayPalTest,
  QrArt,
  Zahlungsdaten,
  Zahlungshinweis,
  Zahlungsverbindung,
  ZahlungsverbindungPatch,
} from "../types/zahlungshinweis";

const BASIS = "/cotisations";

export async function listErinnerungsregeln(): Promise<ErinnerungsRegel[]> {
  return (await apiClient.get<ErinnerungsRegel[]>(`${BASIS}/erinnerungsregeln/`)).data;
}

export async function aendereErinnerungsregel(
  art: ErinnerungsArt,
  payload: ErinnerungsRegelPatch,
): Promise<ErinnerungsRegel> {
  return (await apiClient.patch<ErinnerungsRegel>(`${BASIS}/erinnerungsregeln/${art}/`, payload))
    .data;
}

export async function listZahlungshinweise(
  quelle: HinweisQuelle,
  objekte: string[],
): Promise<Zahlungshinweis[]> {
  const params = { quelle, objekte: objekte.join(",") };
  return (await apiClient.get<Zahlungshinweis[]>(`${BASIS}/zahlungshinweise/`, { params })).data;
}

export async function sendeZahlungshinweise(
  payload: HinweisSendenPayload,
): Promise<Record<string, HinweisErgebnis>> {
  const { data } = await apiClient.post<{ ergebnis: Record<string, HinweisErgebnis> }>(
    `${BASIS}/zahlungshinweise/`,
    payload,
  );
  return data.ergebnis;
}

export async function getZahlungsdaten(): Promise<Zahlungsdaten> {
  return (await apiClient.get<Zahlungsdaten>(`${BASIS}/zahlungsdaten/`)).data;
}

export async function getZahlungsverbindung(): Promise<Zahlungsverbindung> {
  return (await apiClient.get<Zahlungsverbindung>(`${BASIS}/zahlungsverbindung/`)).data;
}

export async function aendereZahlungsverbindung(
  payload: ZahlungsverbindungPatch,
): Promise<Zahlungsverbindung> {
  return (await apiClient.patch<Zahlungsverbindung>(`${BASIS}/zahlungsverbindung/`, payload)).data;
}

export async function testePayPal(): Promise<PayPalTest> {
  return (await apiClient.post<PayPalTest>(`${BASIS}/zahlungsverbindung/paypal-testen/`)).data;
}

/** `null` entfernt das Bild. */
export async function setzeQrBild(art: QrArt, datei: File | null): Promise<Zahlungsverbindung> {
  const url = `${BASIS}/zahlungsverbindung/qr/${art}/`;
  if (!datei) return (await apiClient.delete<Zahlungsverbindung>(url)).data;
  const formData = new FormData();
  formData.append("bild", datei);
  return (await apiClient.post<Zahlungsverbindung>(url, formData)).data;
}
