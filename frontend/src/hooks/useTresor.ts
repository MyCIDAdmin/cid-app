/** Hooks des Tresors. Entschlüsseltes kommt nie in den Abfrage-Speicher, nur Listen ohne Inhalt. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

import * as api from "../api/tresor";
import * as krypto from "../utils/tresorKrypto";

const ALLE = ["tresor"] as const;
export const SPERRE_MINUTEN = 5;

export const useTresorStatus = () =>
  useQuery({ queryKey: [...ALLE, "status"], queryFn: api.getStatus, staleTime: 0 });
export const useEintraege = () =>
  useQuery({ queryKey: [...ALLE, "eintraege"], queryFn: api.getEintraege, staleTime: 0 });
export const useZugaenge = () =>
  useQuery({ queryKey: [...ALLE, "zugaenge"], queryFn: api.getZugaenge, staleTime: 0 });

export function useTresorAktion<A, R>(mutationFn: (arg: A) => Promise<R>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn,
    gcTime: 0,
    onSettled: () => qc.invalidateQueries({ queryKey: ALLE }),
  });
}

/** Sperrt nach fünf Minuten ohne Eingabe, auch wenn das Gerät inzwischen geschlafen hat. */
export function useAutoSperre(offen: boolean, sperren: () => void) {
  const zuletzt = useRef(0);
  useEffect(() => {
    if (!offen) return;
    zuletzt.current = Date.now();
    const pruefen = () => {
      if (Date.now() - zuletzt.current > SPERRE_MINUTEN * 60_000) sperren();
    };
    const aktiv = () => {
      pruefen();
      zuletzt.current = Date.now();
    };
    const uhr = window.setInterval(pruefen, 5_000);
    window.addEventListener("pointerdown", aktiv, true);
    window.addEventListener("keydown", aktiv, true);
    document.addEventListener("visibilitychange", pruefen);
    return () => {
      window.clearInterval(uhr);
      window.removeEventListener("pointerdown", aktiv, true);
      window.removeEventListener("keydown", aktiv, true);
      document.removeEventListener("visibilitychange", pruefen);
    };
  }, [offen, sperren]);
}

/** Neuer Tresorschlüssel : alles im Browser neu verschlüsseln, der Server tauscht es auf einmal. */
export async function schluesselWechseln(
  alt: CryptoKey,
  code: string,
  code_ort: string,
  entfernt: string | null,
) {
  const [alles, zugaenge, neu] = await Promise.all([
    api.getAlles("rotieren"),
    api.getZugaenge(),
    krypto.neuerTresorschluessel(),
  ]);
  const um = async (id: string, inhalt: string) =>
    krypto.eintragVerschluesseln(neu, id, await krypto.eintragEntschluesseln(alt, id, inhalt));
  const { version } = await api.rotieren({
    ...(await krypto.mitCodeVerpacken(neu, code)),
    code_ort,
    version: alles.version,
    entfernt,
    zugaenge: await Promise.all(
      zugaenge
        .filter((z) => z.freigeschaltet && z.id !== entfernt)
        .map(async (z) => ({
          id: z.id,
          tresor_schluessel: await krypto.fuerPerson(neu, z.oeffentlicher_schluessel),
        })),
    ),
    eintraege: await Promise.all(
      alles.eintraege.map(async (e) => ({
        id: e.id,
        revision: e.revision,
        inhalt: await um(e.id, e.inhalt),
      })),
    ),
    verlauf: await Promise.all(
      alles.verlauf.map(async (v) => ({ id: v.id, inhalt: await um(v.eintrag, v.inhalt) })),
    ),
  });
  return { schluessel: neu, version };
}
