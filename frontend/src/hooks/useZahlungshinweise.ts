/** Hooks React Query — Zahlungserinnerungen, Hinweise von Hand, Bank- und PayPal-Daten. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import * as api from "../api/zahlungshinweise";
import type {
  ErinnerungsArt,
  ErinnerungsRegelPatch,
  HinweisQuelle,
  HinweisSendenPayload,
  QrArt,
  ZahlungsverbindungPatch,
} from "../types/zahlungshinweis";

const keys = {
  regeln: ["erinnerungsregeln"] as const,
  hinweise: ["zahlungshinweise"] as const,
  daten: ["zahlungsdaten"] as const,
  verbindung: ["zahlungsverbindung"] as const,
};

export function useErinnerungsregeln() {
  return useQuery({ queryKey: keys.regeln, queryFn: api.listErinnerungsregeln });
}

export function useAendereErinnerungsregel() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ art, payload }: { art: ErinnerungsArt; payload: ErinnerungsRegelPatch }) =>
      api.aendereErinnerungsregel(art, payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.regeln }),
  });
}

/** Protokoll zu den angegebenen Zahlungen, neueste zuerst. */
export function useZahlungshinweise(quelle: HinweisQuelle, objekte: string[], aktiv = true) {
  return useQuery({
    queryKey: [...keys.hinweise, quelle, objekte],
    queryFn: () => api.listZahlungshinweise(quelle, objekte),
    enabled: aktiv && objekte.length > 0,
  });
}

export function useSendeZahlungshinweise() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: HinweisSendenPayload) => api.sendeZahlungshinweise(payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.hinweise }),
  });
}

export function useZahlungsdaten() {
  return useQuery({
    queryKey: keys.daten,
    queryFn: api.getZahlungsdaten,
    staleTime: 5 * 60 * 1000,
  });
}

export function useZahlungsverbindung() {
  return useQuery({ queryKey: keys.verbindung, queryFn: api.getZahlungsverbindung });
}

export function useAendereZahlungsverbindung() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: ZahlungsverbindungPatch) => api.aendereZahlungsverbindung(payload),
    onSuccess: (daten) => {
      queryClient.setQueryData(keys.verbindung, daten);
      return queryClient.invalidateQueries({ queryKey: keys.daten });
    },
  });
}

export function useSetzeQrBild(art: QrArt) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (datei: File | null) => api.setzeQrBild(art, datei),
    onSuccess: (daten) => {
      queryClient.setQueryData(keys.verbindung, daten);
      return queryClient.invalidateQueries({ queryKey: keys.daten });
    },
  });
}

export function useTestePayPal() {
  return useMutation({ mutationFn: () => api.testePayPal() });
}
