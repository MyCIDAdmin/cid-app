/**
 * Mensch-Prüfung für die beiden Registrierungsseiten : löst die Aufgabe schon beim Ausfüllen im
 * Hintergrund. `mitPruefung(senden)` hängt das Ergebnis an und holt einmal eine neue Aufgabe, wenn
 * die alte abgelaufen ist (z. B. Seite lange offen gelassen). Hat das Handy das versteckte Feld
 * automatisch ausgefüllt, wird es vor dem zweiten Versuch geleert : Niemand sieht das Feld, also
 * könnte es auch niemand selbst berichtigen.
 */
import { useCallback, useEffect, useRef } from "react";
import { isAxiosError } from "axios";

import { getMenschAufgabe, type MenschPruefung } from "../api/auth";
import { loeseAufgabe } from "../utils/mensch";

const MINDESTALTER_MS = 3500; // der Server verlangt mindestens 3 Sekunden

async function neueLoesung(): Promise<{ mensch: MenschPruefung; ab: number }> {
  const { aufgabe, bits } = await getMenschAufgabe();
  const ab = Date.now() + MINDESTALTER_MS;
  return { mensch: { aufgabe, loesung: await loeseAufgabe(aufgabe, bits) }, ab };
}

export function useMensch() {
  const laeuft = useRef<ReturnType<typeof neueLoesung> | null>(null);
  const falle = useRef<HTMLInputElement>(null);

  const starten = useCallback(() => {
    laeuft.current = neueLoesung();
    laeuft.current.catch(() => (laeuft.current = null)); // beim Absenden erneut versuchen
    return laeuft.current;
  }, []);

  useEffect(() => {
    void starten().catch(() => undefined);
  }, [starten]);

  const mitPruefung = useCallback(
    async (senden: (extra: { mensch: MenschPruefung; website?: string }) => Promise<void>) => {
      const versuch = async () => {
        const { mensch, ab } = await (laeuft.current ?? starten());
        const warten = ab - Date.now();
        if (warten > 0) await new Promise((weiter) => setTimeout(weiter, warten));
        await senden({ mensch, website: falle.current?.value || undefined });
      };
      try {
        await versuch();
      } catch (fehler) {
        const code = isAxiosError<{ code?: string }>(fehler) && fehler.response?.data?.code;
        if (code !== "mensch_pruefung") throw fehler;
        if (falle.current) falle.current.value = "";
        void starten().catch(() => undefined);
        await versuch();
      }
    },
    [starten],
  );

  return { mitPruefung, falle };
}
