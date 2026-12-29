/** Hooks React Query — Aktivität (Release 20). */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import * as aktivitaetApi from "../api/aktivitaet";
import type { AuffaelligkeitStatus, JournalFilter } from "../types/aktivitaet";

const keys = {
  all: ["aktivitaet"] as const,
  uebersicht: (tage: number) => [...keys.all, "uebersicht", tage] as const,
  journal: (filter: JournalFilter) => [...keys.all, "journal", filter] as const,
  aktionen: () => [...keys.all, "aktionen"] as const,
  nutzung: (tage: number) => [...keys.all, "nutzung", tage] as const,
  berichte: () => [...keys.all, "berichte"] as const,
  bericht: (jahr: number, monat: number) => [...keys.all, "bericht", jahr, monat] as const,
  pflege: () => [...keys.all, "pflege"] as const,
  reviews: () => [...keys.all, "reviews"] as const,
  review: (id: string) => [...keys.all, "review", id] as const,
  sperren: () => [...keys.all, "sperren"] as const,
  auffaelligkeiten: (status: AuffaelligkeitStatus) =>
    [...keys.all, "auffaelligkeiten", status] as const,
};

export function useUebersicht(tage: number) {
  return useQuery({
    queryKey: keys.uebersicht(tage),
    queryFn: () => aktivitaetApi.getUebersicht(tage),
    placeholderData: keepPreviousData,
  });
}

export function useJournal(filter: JournalFilter) {
  return useQuery({
    queryKey: keys.journal(filter),
    queryFn: () => aktivitaetApi.getJournal(filter),
    placeholderData: keepPreviousData,
  });
}

export function useAktionen() {
  return useQuery({
    queryKey: keys.aktionen(),
    queryFn: aktivitaetApi.getAktionen,
    staleTime: 5 * 60 * 1000,
  });
}

export function useAuffaelligkeiten(status: AuffaelligkeitStatus) {
  return useQuery({
    queryKey: keys.auffaelligkeiten(status),
    queryFn: () => aktivitaetApi.getAuffaelligkeiten(status),
    placeholderData: keepPreviousData,
  });
}

export function useAuffaelligkeitErledigen() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: aktivitaetApi.erledigeAuffaelligkeit,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}

export function useSperren() {
  return useQuery({ queryKey: keys.sperren(), queryFn: aktivitaetApi.getSperren });
}

export function useSperreAufheben() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: aktivitaetApi.hebeSperreAuf,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}

export function useNutzung(tage: number) {
  return useQuery({
    queryKey: keys.nutzung(tage),
    queryFn: () => aktivitaetApi.getNutzung(tage),
    placeholderData: keepPreviousData,
  });
}

export function useBerichte() {
  return useQuery({ queryKey: keys.berichte(), queryFn: aktivitaetApi.getBerichte });
}

export function useBericht(jahr: number | null, monat: number | null) {
  return useQuery({
    queryKey: keys.bericht(jahr ?? 0, monat ?? 0),
    queryFn: () => aktivitaetApi.getBericht(jahr as number, monat as number),
    enabled: jahr !== null && monat !== null,
  });
}

export function useBerichtErzeugen() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: aktivitaetApi.erzeugeBericht,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}

export function useBerichtSenden() {
  return useMutation({ mutationFn: aktivitaetApi.sendeBericht });
}

export function useReviews() {
  return useQuery({ queryKey: keys.reviews(), queryFn: aktivitaetApi.getReviews });
}

export function useReview(id: string | null) {
  return useQuery({
    queryKey: keys.review(id ?? ""),
    queryFn: () => aktivitaetApi.getReview(id as string),
    enabled: id !== null,
  });
}

export function useReviewAnlegen() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: aktivitaetApi.legeReviewAn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}

export function useKontoEntscheiden() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: aktivitaetApi.entscheideKonto,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}

export function useReviewAbschliessen() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: aktivitaetApi.schliesseReviewAb,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}

export function usePflege() {
  return useQuery({ queryKey: keys.pflege(), queryFn: aktivitaetApi.getPflege });
}

export function usePflegeSpeichern() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: aktivitaetApi.speicherePflege,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}

export function usePflegeAusfuehren() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: aktivitaetApi.fuehrePflegeAus,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}

export function useTotpErinnerung() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (user?: string) => aktivitaetApi.sendeTotpErinnerung(user),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.all }),
  });
}

/** Zahl der offenen Auffälligkeiten für das Zähler-Zeichen im Menü (nur für App-Admins). */
export function useOffeneAuffaelligkeiten(aktiv: boolean) {
  return useQuery({
    queryKey: [...keys.all, "offen-zaehler"] as const,
    queryFn: async () => (await aktivitaetApi.getAuffaelligkeiten("offen")).offen,
    enabled: aktiv,
    staleTime: 60 * 1000,
    refetchInterval: 5 * 60 * 1000,
  });
}

/** Die letzten Ereignisse für „Gerade passiert“; aktualisiert sich alle 30 Sekunden. */
export function useJournalLive() {
  return useQuery({
    queryKey: [...keys.all, "live"] as const,
    queryFn: () => aktivitaetApi.getJournal({ seite: 1, live: "1" }),
    refetchInterval: 30 * 1000,
  });
}
