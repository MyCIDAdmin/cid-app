/** Hooks React Query — Teilzahlungen und Korrekturen bestätigter Zahlungen. */
import { type QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import * as api from "../api/zahlungskorrekturen";
import type { KorrekturPayload, ZahlungsZiel } from "../types/zahlungskorrektur";

const TEILE = ["teilzahlungen"] as const;
const KORREKTUREN = ["zahlungskorrekturen"] as const;

/** Eine Zahlung berührt Mitgliedschaft, Anmeldungen, Shop und Finanzen : alles neu laden. */
function allesNeu(queryClient: QueryClient) {
  return queryClient.invalidateQueries();
}

export function useTeilzahlungen(ziel: ZahlungsZiel) {
  return useQuery({
    queryKey: [...TEILE, ziel.quelle, ziel.objekt],
    queryFn: () => api.listTeilzahlungen(ziel),
  });
}

/** Lädt bewusst nicht selbst neu : mit dem letzten Teil verschwände die Zeile samt Fenster aus
 * „Ausstehend“, bevor das Ergebnis zu lesen ist. Das Fenster ruft beim Schließen `useAllesNeu`. */
export function useErfasseTeilzahlung() {
  return useMutation({ mutationFn: api.erfasseTeilzahlung });
}

export function useAllesNeu() {
  const queryClient = useQueryClient();
  return () => allesNeu(queryClient);
}

export function useKorrekturen(filter: Partial<ZahlungsZiel> & { status?: "offen" }) {
  return useQuery({
    queryKey: [...KORREKTUREN, filter],
    queryFn: () => api.listKorrekturen(filter),
  });
}

export function useKorrekturVorschau(payload: KorrekturPayload, aktiv: boolean) {
  return useQuery({
    queryKey: [...KORREKTUREN, "vorschau", payload.quelle, payload.objekt, payload.aktion],
    queryFn: () => api.korrekturVorschau(payload),
    enabled: aktiv,
    retry: false,
  });
}

export function useBeantrageKorrektur() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: api.beantrageKorrektur,
    onSuccess: () => allesNeu(queryClient),
  });
}

export function useEntscheideKorrektur() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      wahl,
      grund,
    }: {
      id: string;
      wahl: "genehmigen" | "ablehnen" | "zurueckziehen";
      grund?: string;
    }) => api.entscheideKorrektur(id, wahl, grund),
    onSuccess: () => allesNeu(queryClient),
  });
}
