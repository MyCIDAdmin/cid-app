/** Hooks React Query — Datenschutz (Löschanträge und Anonymisierung). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import * as api from "../api/datenschutz";

const ALLE = ["datenschutz"] as const;

export function useMeinAntrag() {
  return useQuery({ queryKey: [...ALLE, "mein"], queryFn: api.getMeinAntrag });
}

/** `grund` = Antrag stellen, `null` = Antrag zurückziehen. */
export function useMeinAntragAendern() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (grund: string | null) =>
      grund === null ? api.ziehAntragZurueck() : api.stelleAntrag(grund),
    onSuccess: (neu) => qc.setQueryData([...ALLE, "mein"], neu),
  });
}

export function useVorgaenge() {
  return useQuery({ queryKey: [...ALLE, "vorgaenge"], queryFn: api.getVorgaenge });
}

export function useVorschlaege(aktiv: boolean) {
  return useQuery({
    queryKey: [...ALLE, "vorschlaege"],
    queryFn: api.getVorschlaege,
    enabled: aktiv,
  });
}

export function usePersonensuche(q: string) {
  return useQuery({
    queryKey: [...ALLE, "personen", q],
    queryFn: () => api.suchePersonen(q),
    enabled: q.trim().length >= 2,
  });
}

export function useVorschau(person: api.Person) {
  return useQuery({
    queryKey: [...ALLE, "vorschau", person.membre, person.user],
    queryFn: () => api.getVorschau(person),
    staleTime: 0,
  });
}

function useAktion<A, R>(mutationFn: (arg: A) => Promise<R>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: () => qc.invalidateQueries({ queryKey: ALLE }),
  });
}
export const useAnonymisieren = () => useAktion(api.anonymisiere);
export const useAblehnen = () => useAktion(api.lehneAb);
export const useArchiv = () => useMutation({ mutationFn: api.oeffneArchiv });
