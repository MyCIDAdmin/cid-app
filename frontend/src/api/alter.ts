/** Client API — Altersgrenze (backend/apps/accounts/alter_views.py). */
import { apiClient } from "./client";

export interface AlterStand {
  status: "ok" | "fehlt" | "unter_18";
  frei_ab: string | null;
}

export interface GesperrtesKonto {
  id: string;
  name: string;
  email: string;
  geburtsdatum: string;
  frei_ab: string;
  mitglied: boolean;
}

export async function getAlterStand(): Promise<AlterStand> {
  return (await apiClient.get<AlterStand>("/auth/alter/")).data;
}

export async function gebeGeburtsdatumAn(geburtsdatum: string): Promise<AlterStand> {
  return (await apiClient.post<AlterStand>("/auth/alter/", { geburtsdatum, richtig: true })).data;
}

export async function listGesperrteKonten(): Promise<GesperrtesKonto[]> {
  return (await apiClient.get<GesperrtesKonto[]>("/auth/alter/gesperrt/")).data;
}

export async function berichtigeGeburtsdatum(eingabe: {
  id: string;
  geburtsdatum: string;
  begruendung: string;
}): Promise<AlterStand> {
  const { id, ...payload } = eingabe;
  return (await apiClient.post<AlterStand>(`/auth/alter/gesperrt/${id}/`, payload)).data;
}
