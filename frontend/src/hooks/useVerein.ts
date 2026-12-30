import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import * as api from "../api/verein";
import type { KnotenPayload } from "../types/verein";

const ALLE = ["verein"] as const;

export function useOrganigramm(filter: api.OrganigrammFilter = {}) {
  return useQuery({
    queryKey: [...ALLE, "organigramm", filter],
    queryFn: () => api.holeOrganigramm(filter),
    // Die Bild-Adressen gelten 15 Minuten.
    staleTime: 5 * 60_000,
  });
}

export function useMeinEintrag() {
  return useQuery({ queryKey: [...ALLE, "mein"], queryFn: api.holeMeinenEintrag });
}

export function useEntwurf() {
  return useQuery({ queryKey: [...ALLE, "entwurf"], queryFn: api.holeEntwurf });
}

export function useStaende(enabled: boolean) {
  return useQuery({ queryKey: [...ALLE, "staende"], queryFn: api.holeStaende, enabled });
}

function useAktion<V, R>(mutationFn: (v: V) => Promise<R>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: () => client.invalidateQueries({ queryKey: ALLE }),
  });
}

export const useBewerben = () =>
  useAktion((v: { id: string; nachricht: string; verfuegbarkeit: string }) =>
    api.bewerben(v.id, { nachricht: v.nachricht, verfuegbarkeit: v.verfuegbarkeit }),
  );
export const useEntscheiden = () => useAktion(api.entscheide);
export const useMeinFoto = () => useAktion(api.meinFoto);
export const useKnotenSpeichern = () =>
  useAktion((v: { id: string | null; payload: KnotenPayload }) =>
    api.speichereKnoten(v.id, v.payload),
  );
export const useKnotenLoeschen = () => useAktion(api.loescheKnoten);
export const useKnotenVerschieben = () =>
  useAktion((v: { id: string; richtung: "hoch" | "runter" }) =>
    api.verschiebeKnoten(v.id, v.richtung),
  );
export const useAusschreiben = () =>
  useAktion((v: { id: string; oeffentlich: boolean; frist: string | null }) =>
    api.schreibeAus(v.id, { oeffentlich: v.oeffentlich, frist: v.frist }),
  );
export const useVeroeffentlichen = () => useAktion(api.veroeffentliche);
export const useWiederherstellen = () => useAktion(api.stelleWiederHer);
export const useFreigabe = () => useAktion((_: void) => api.bitteUmFreigabe());
export const useUeberUnsSpeichern = () => useAktion(api.speichereUeberUnsTexte);

export function useUeberUnsTexte() {
  return useQuery({
    queryKey: [...ALLE, "ueber-uns"],
    queryFn: api.holeUeberUnsTexte,
    staleTime: 5 * 60_000,
  });
}

export function useUeberUnsVorgabe(felder: string[]) {
  return useQuery({
    queryKey: ["verein-vorgabe"],
    queryFn: () => api.holeUeberUnsVorgabe(felder),
    staleTime: Infinity,
  });
}
